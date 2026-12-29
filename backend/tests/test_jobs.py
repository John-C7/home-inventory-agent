"""Spec 057: slow work runs as jobs, one at a time, and never holds up a save."""
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from .conftest import app_client, build_room, git
from lastseen import jobs, proc, reminders, sync, worldrepo
from lastseen.api import create_app
from lastseen.errors import DomainError
from lastseen.proc import TookTooLong, check_time, run, time_limit
from lastseen.service import World
from lastseen.util import iso, now
from lastseen.worldrepo import WorldBusyError

sc = pytest.mark.scenario
posix = pytest.mark.skipif(os.name == "nt", reason="uses a shell script as the slow remote")


def bare(path: Path, hook: str | None = None) -> Path:
    subprocess.run(["git", "init", "--bare", "-q", str(path)], check=True)
    if hook:
        script = path / "hooks" / "pre-receive"
        script.write_text(f"#!/bin/sh\n{hook}\n")
        script.chmod(0o755)
    return path


def tip(remote: Path, branch: str) -> str:
    return subprocess.run(["git", "--git-dir", str(remote), "rev-parse", f"refs/heads/{branch}"],
                          capture_output=True, text=True).stdout.strip()


def until(check, seconds: float = 15.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if out := check():
            return out
        time.sleep(0.02)
    raise AssertionError("it never happened")


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(jobs, "TICK_S", 0.1)
    monkeypatch.setattr(jobs, "ANSWER_S", 30.0)


@pytest.fixture
def runner(world, fast):
    r = jobs.JobRunner(world)
    yield r
    r.stop()


def last(world, kind) -> dict:
    return jobs.load(world.data_dir)["last"].get(kind) or {}


@posix
@sc("SC-057-01")
def test_a_save_doesnt_wait_for_a_slow_push(world, runner, tmp_path):
    ids = build_room(world)
    started, go = tmp_path / "started", tmp_path / "go"
    remote = bare(tmp_path / "slow.git", f"touch {started}; while [ ! -e {go} ]; do sleep 0.05; done")
    sync.configure_sync(world, str(remote))
    runner.start()
    out = {}
    push = threading.Thread(target=lambda: out.update(runner.ask("push")))
    push.start()
    until(started.exists)
    before = world.repo.head()
    world.create_item({"name": "Keys", "location": ids["shelf"]})      # would hang here if the push held a lock
    assert push.is_alive()
    go.touch()
    push.join(15)
    assert out["last_synced_head"] == tip(remote, "main") == before    # what it had when it began…
    assert not out["up_to_date"] and not sync.sync_status(world)["up_to_date"]      # …and it says so


@posix
@sc("SC-057-02")
def test_a_push_that_hangs_is_stopped_with_what_it_started(world, tmp_path, monkeypatch):
    build_room(world)
    pid = tmp_path / "pid"
    sync.configure_sync(world, str(bare(tmp_path / "dead.git", f"echo $$ > {pid}; exec sleep 60")))
    monkeypatch.setitem(jobs.KINDS, "push", jobs.Kind("Push", jobs.KINDS["push"].run, 1.5))
    t = time.monotonic()
    with pytest.raises(DomainError) as exc:
        jobs.do(world, "push")
    assert exc.value.code == "job_too_slow" and time.monotonic() - t < 12
    assert "stopped" in last(world, "push")["detail"] and not last(world, "push")["ok"]
    hung = int(pid.read_text())

    def gone():
        try:
            return Path(f"/proc/{hung}/stat").read_text().split()[2] == "Z" if Path("/proc").exists() else os.kill(hung, 0)
        except (FileNotFoundError, ProcessLookupError):
            return True
    until(gone, 5)


@posix
@sc("SC-057-02")
def test_closing_stops_a_running_job_and_starts_it_again_next_time(world, runner, tmp_path):
    build_room(world)
    started, go = tmp_path / "started", tmp_path / "go"
    remote = bare(tmp_path / "slow.git", f"touch {started}; for i in $(seq 1200); do [ -e {go} ] && exit 0; sleep 0.05; done; exit 1")
    sync.configure_sync(world, str(remote))
    runner.start()
    runner.add("push")
    until(started.exists)
    t = time.monotonic()
    runner.stop()
    assert time.monotonic() - t < 8
    assert [j["kind"] for j in jobs.load(world.data_dir)["waiting"]] == ["push"] and not last(world, "push")
    go.touch()
    runner.start()
    until(lambda: last(world, "push").get("ok"))
    assert tip(remote, "main") == world.repo.head()


@sc("SC-057-03")
def test_saves_go_on_while_the_history_is_packed(world, monkeypatch):
    ids = build_room(world)
    world.create_item({"name": "Keys", "location": ids["shelf"]})
    real, packing, saved = world.repo.git, threading.Event(), threading.Event()

    def git_(*args, **kwargs):
        if args[0] == "repack":
            packing.set()
            assert saved.wait(20), "a save waited for the packing"
        return real(*args, **kwargs)
    monkeypatch.setattr(world.repo, "git", git_)
    pack = threading.Thread(target=world.compact_storage)
    pack.start()
    assert packing.wait(10)
    for place in ("ntop", "shelf", "ntop"):
        world.record_sighting({"item": "keys", "location": ids[place]})
    saved.set()
    pack.join(30)
    monkeypatch.undo()
    assert world.repo.storage_stats()["packed_objects"] > 0
    assert git(world, "fsck", "--strict") == ""
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before and world.store.item("keys")["last_seen"]["location"] == ids["ntop"]


@sc("SC-057-03")
def test_a_state_that_comes_back_during_a_pack_is_kept(world):
    """A save can bring back a file exactly as it was. Its blob may be one git was about to drop as unused."""
    build_room(world)
    blob = world.repo.git("hash-object", "-w", "--stdin", input_text="brought back\n").strip()
    world.repo.git("repack", "-a", "-d", "-q")
    world.repo.compact()
    assert git(world, "cat-file", "-p", blob) == "brought back\n"


@sc("SC-057-03")
def test_packing_starts_by_itself_and_not_in_a_save(world, runner, monkeypatch):
    monkeypatch.setenv("LASTSEEN_AUTO_COMPACT", "4")
    ran = []
    monkeypatch.setattr(world.repo, "compact", lambda real=world.repo.compact: (ran.append(threading.current_thread().name), real())[1])
    build_room(world)                                       # 7 changes, whoever made them
    assert ran == []
    runner.start()
    until(lambda: last(world, "pack").get("ok"))
    time.sleep(0.4)
    assert ran == ["lastseen-jobs"]                         # once, until there are 4 new ones
    for i in range(4):
        world.create_location({"name": f"R{i}", "kind": "room", "parent": "home"})
    until(lambda: len(ran) == 2)
    runner.stop()
    monkeypatch.setenv("LASTSEEN_AUTO_COMPACT", "0")
    assert not runner._due("pack", {})


@sc("SC-057-04")
def test_only_one_program_does_a_job(world, runner):
    build_room(world)
    hold = subprocess.Popen([sys.executable, "-c",
                             "import sys; from pathlib import Path; from lastseen.jobs import one_at_a_time\n"
                             "with one_at_a_time(Path(sys.argv[1])): print('held', flush=True); sys.stdin.readline()",
                             str(world.data_dir)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert hold.stdout.readline().strip() == "held"
    with pytest.raises(WorldBusyError):
        jobs.do(world, "pack", wait=0.1)
    assert world.create_location({"name": "Hall", "kind": "room", "parent": "home"})["commit"]     # saving isn't a job
    hold.communicate("\n")
    assert jobs.do(world, "pack")["head"] == world.repo.head()


@sc("SC-057-04")
def test_a_job_of_the_clocks_waits_for_another_programs(world, runner, monkeypatch):
    build_room(world)
    monkeypatch.setattr(jobs, "BUSY_S", 0)
    monkeypatch.setattr(jobs, "do", lambda *a, real=jobs.do, **k: real(*a, **k, wait=0))
    runner.start()
    with jobs.one_at_a_time(world.data_dir):
        runner.add("pack")
        time.sleep(0.5)
        assert not last(world, "pack")
    until(lambda: last(world, "pack").get("ok"))


@sc("SC-057-05")
def test_jobs_survive_a_restart_but_a_squash_isnt_repeated(world, fast):
    build_room(world)
    job = {"id": "j_1", "args": {}, "by": "clock", "asked_at": iso(now()), "tries": 0}
    with jobs._changing(world.data_dir) as state:
        state["running"] = job | {"kind": "pack", "started_at": iso(now())}
        state["waiting"] = [job | {"id": "j_2", "kind": "clean", "args": {"dry_run": False}}]
    first = jobs.JobRunner(world)
    first.start()
    until(lambda: last(world, "pack").get("ok") and last(world, "clean").get("ok"))
    first.stop()

    with jobs._changing(world.data_dir) as state:
        state["running"] = job | {"kind": "archive", "args": {"squash": True}, "started_at": iso(now())}
    head = world.repo.head()
    second = jobs.JobRunner(world)
    second.start()
    until(lambda: "stopped while" in last(world, "archive").get("detail", ""))
    time.sleep(0.3)
    second.stop()
    state = jobs.load(world.data_dir)
    assert world.repo.head() == head and not state["waiting"] and not state["running"]


@sc("SC-057-05")
def test_a_jobs_file_that_makes_no_sense_stops_nothing(world, runner):
    jobs.jobs_path(world.data_dir).parent.mkdir(exist_ok=True)
    jobs.jobs_path(world.data_dir).write_text('{"waiting": [1, {"kind": "format-disk", "id": "x"}], "last": 3}')
    runner.start()
    assert runner.ask("pack")["head"] == world.repo.head()


@sc("SC-057-06")
def test_the_clocks_job_is_tried_again_and_yours_tells_you(world, runner, tmp_path, monkeypatch):
    build_room(world)
    sync.configure_sync(world, "https://john:hunter2@127.0.0.1:1/home.git")
    monkeypatch.setattr(jobs, "RETRY_MIN", (0, 0, 60))
    runner.start()
    with pytest.raises(DomainError) as exc:
        runner.ask("push")
    assert exc.value.code == "sync_push_failed" and not jobs.load(world.data_dir)["waiting"]
    assert "hunter2" not in last(world, "push")["detail"] and "hunter2" not in exc.value.detail
    runner.add("push")
    waiting = until(lambda: [j for j in jobs.load(world.data_dir)["waiting"] if j["tries"] == 3])
    assert datetime.fromisoformat(waiting[0]["not_before"]) > now() + timedelta(minutes=55)
    assert last(world, "push")["failures"] == 4


@sc("SC-057-07")
def test_nightly_work_catches_up(world, tmp_path):
    night = datetime(2026, 12, 29, 3, 0).astimezone()
    ran = lambda t: {"started_at": iso(t)}      # noqa: E731
    assert jobs.nightly_due({}, night)
    assert not jobs.nightly_due(ran(night), night + timedelta(hours=20))
    assert jobs.nightly_due(ran(night), night + timedelta(hours=24))
    assert jobs.nightly_due(ran(night - timedelta(minutes=1)), night + timedelta(hours=7))      # off at 3, on at 10
    assert not jobs.nightly_due(ran(night - timedelta(hours=5)), night - timedelta(hours=1))

    build_room(world)
    runner = jobs.JobRunner(world)
    assert not runner._due("push", {})
    sync.configure_sync(world, str(bare(tmp_path / "r.git")), auto_push_on_compact=True)
    assert runner._due("push", {})
    jobs.do(world, "push")
    assert not runner._due("push", {})                      # nothing new to send
    build = world.create_location({"name": "Hall", "kind": "room", "parent": "home"})
    assert build and runner._due("push", {}) and not runner._due("push", {"push": last(world, "push")})


@sc("SC-057-07")
def test_reminders_are_due_by_their_interval(world):
    t = now()
    reminders.save_config(world.data_dir, {"enabled": True, "interval_minutes": 30, "webhook_url": "https://93.184.216.34/x"})
    due = lambda last_, since: reminders.is_due(world.data_dir, last_, since)        # noqa: E731
    assert not due({}, t) and due({}, t - timedelta(minutes=31))
    assert not due({"started_at": iso(t - timedelta(minutes=5))}, t - timedelta(hours=5))
    reminders.save_config(world.data_dir, {"enabled": False})
    assert not due({}, t - timedelta(hours=5))


@sc("SC-057-08")
def test_a_squashed_history_goes_to_a_new_branch(world, tmp_path):
    build_room(world)
    remote = bare(tmp_path / "r.git")
    sync.configure_sync(world, str(remote))
    jobs.do(world, "push")
    old = tip(remote, "main")
    jobs.do(world, "archive", {"squash": True})
    out = jobs.do(world, "push")
    assert out["pushed_branch"].startswith("main-") and tip(remote, out["pushed_branch"]) == world.repo.head()
    assert tip(remote, "main") == old
    world.create_location({"name": "Hall", "kind": "room", "parent": "home"})
    again = jobs.do(world, "push")
    assert again["pushed_branch"] == out["pushed_branch"] and tip(remote, out["pushed_branch"]) == world.repo.head()


@sc("SC-057-08")
def test_a_remote_with_another_history_is_never_written_over(world, tmp_path):
    build_room(world)
    remote = bare(tmp_path / "r.git")
    other = World(tmp_path / "other")
    other.create_location({"name": "Garage", "kind": "room", "parent": "home"})     # two empty homes can be the same commit
    for w in (other, world):
        sync.configure_sync(w, str(remote))
    jobs.do(other, "push")
    theirs = tip(remote, "main")
    out = jobs.do(world, "push")
    assert tip(remote, "main") == theirs and tip(remote, out["pushed_branch"]) == world.repo.head()


@sc("SC-057-09")
@pytest.mark.parametrize("at", ["commit-tree", "update-ref", "reflog", "repack", "prune"])
def test_a_squash_cut_off_leaves_one_history_or_the_other(world, tmp_path, monkeypatch, at):
    ids = build_room(world)
    world.create_item({"name": "Keys", "location": ids["shelf"]})
    lists = {k: v for k, v in world.store.snapshot().items() if k != "commits"}
    count = len(git(world, "rev-list", "HEAD").split())
    real = world.repo.git

    class Killed(BaseException):
        pass

    def git_(*args, **kwargs):
        if args[0] == at:
            raise Killed
        return real(*args, **kwargs)
    monkeypatch.setattr(world.repo, "git", git_)
    with pytest.raises(Killed):
        world.archive_history(squash=True)
    monkeypatch.undo()
    world.store.close()
    again = World(world.data_dir)
    assert len(git(again, "rev-list", "HEAD").split()) in (1, count)
    assert git(again, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main" and git(again, "status", "--porcelain") == ""
    assert set(again.locations) >= set(ids.values()) and again.store.item("keys")["last_seen"]["location"] == ids["shelf"]
    assert {k: len(v) for k, v in again.store.snapshot().items() if k != "commits"} == {k: len(v) for k, v in lists.items()}


@sc("SC-057-10")
def test_a_long_job_answers_202_and_the_list_follows_it(tmp_path, fast, monkeypatch):
    app = create_app(tmp_path / "d", web_dist=tmp_path / "none")
    world, go = app.state.world, threading.Event()
    monkeypatch.setattr(world, "compact_storage", lambda real=world.compact_storage: (go.wait(20), real())[1])
    monkeypatch.setattr(jobs.JobRunner.ask, "__defaults__", (None, 0.3))
    with app_client(app) as c:
        res = c.post("/api/storage/compact")
        assert res.status_code == 202 and res.json()["job"]["kind"] == "pack"
        assert until(lambda: c.get("/api/storage/jobs").json()["running"])["label"] == "Pack the history"
        go.set()
        pack = until(lambda: next(k for k in c.get("/api/storage/jobs").json()["kinds"] if k["kind"] == "pack")["last"])
        assert pack["ok"] and pack["detail"].startswith("Packed")
        assert "head_after" in c.post("/api/storage/archive", json={}).json()
        assert c.post("/api/storage/blobs/prune", json={"apply": True}).json()["dry_run"] is False
        assert c.post("/api/storage/sync/push").json()["error"] == "sync_not_configured"
        assert c.get("/api/storage/jobs").json()["worker"]
    assert app.state.jobs._thread is None


@sc("SC-057-02")
def test_work_without_a_limit_runs_as_before():
    out = proc.run([sys.executable, "-c", "print(input())"], input="hi", text=True)
    assert out.stdout.strip() == "hi"
    with proc.time_limit(20):
        out = proc.run([sys.executable, "-c", "import sys; print(input()); print('x' * 300000); sys.exit(3)"], input="hi", text=True)
    assert out.returncode == 3 and out.stdout.startswith("hi") and len(out.stdout) > 300000


def test_the_command_line_shows_the_jobs(world, capsys):
    from lastseen import cli
    cli.main(["--data", str(world.data_dir), "compact"])
    cli.main(["--data", str(world.data_dir), "jobs"])
    out = capsys.readouterr().out
    assert "Pack the history: ok" in out and "Push to the backup remote: never" in out


# ── what an independent review found (2026-12-29) ───────────────────────────
@sc("SC-057-01")
def test_a_slow_program_gets_its_input_once(world):
    with time_limit(20):
        done = run([sys.executable, "-c", "import sys, time; time.sleep(1.2); print(sys.stdin.read())"], input="hello", text=True)
    assert done.stdout.strip() == "hello"


@sc("SC-057-08")
def test_a_squash_after_a_push_really_drops_the_old_history(world, tmp_path):
    build_room(world)
    remote = bare(tmp_path / "nas.git")
    sync.configure_sync(world, str(remote))
    sync.sync_push(world)
    old = world.repo.head()
    world.archive_history(squash=True)
    assert git(world, "rev-list", "--all", "--count").strip() == "1"
    assert subprocess.run(["git", "cat-file", "-e", old], cwd=world.repo.root, capture_output=True).returncode != 0
    world.create_location({"name": "Hall", "kind": "room", "parent": "home"})
    assert sync.sync_push(world)["up_to_date"] and tip(remote, "main") == old


@sc("SC-057-03")
def test_saves_go_on_while_the_history_is_bundled(world, monkeypatch, tmp_path):
    """What is saved while a squash writes its bundle is in the bundle in the end."""
    build_room(world)
    real, late = world.repo.bundle, []

    def bundle(dest):
        real(dest)
        if not late:
            t = threading.Thread(target=lambda: late.append(world.create_location({"name": "Late", "kind": "room", "parent": "home"})))
            t.start(), t.join(10)
            assert late, "a save waited for the bundle"
    monkeypatch.setattr(world.repo, "bundle", bundle)
    out = tmp_path / "all.bundle"
    res = world.archive_history(out, squash=True)
    assert late[0]["commit"] == res["head_before"] in subprocess.run(["git", "bundle", "list-heads", str(out)], capture_output=True,
                                                                     text=True, cwd=world.repo.root).stdout
    assert late[0]["id"] in world.locations and git(world, "rev-list", "HEAD", "--count").strip() == "1"


@sc("SC-057-09")
def test_a_squash_that_runs_out_of_time_says_it_happened(world, monkeypatch):
    build_room(world)
    real = world.repo.git

    def git_(*args, **kwargs):
        if args[0] == "repack":
            raise TookTooLong("over")
        return real(*args, **kwargs)
    monkeypatch.setattr(world.repo, "git", git_)
    res = jobs.do(world, "archive", {"squash": True})
    assert res["squashed"] and not res["space_freed"] and world.store.count("commits") == 1
    assert last(world, "archive")["ok"] and "take up space" in last(world, "archive")["detail"]


@sc("SC-057-09")
def test_locks_that_git_left_when_the_power_went_are_cleared(world):
    build_room(world)
    with world.repo.file_lock():
        world.repo._mark_saving()
    for name in ("refs/heads/main.lock", "packed-refs.lock"):
        (world.repo.root / ".git" / name).write_text("")
    assert world.create_location({"name": "Hall", "kind": "room", "parent": "home"})["commit"]


@sc("SC-057-05")
def test_closing_during_a_squash_says_so_next_time(world, fast, monkeypatch):
    build_room(world)
    going = threading.Event()

    def slow(*_a, **_k):
        going.set()
        while True:
            time.sleep(0.02)
            check_time()
    monkeypatch.setattr(world, "archive_history", slow)
    r = jobs.JobRunner(world)
    r.start()
    assert "job" in r.ask("archive", {"squash": True}, wait=0.1) and going.wait(5)
    r.stop()
    state = jobs.load(world.data_dir)
    assert not state["running"] and not state["waiting"] and "stopped while" in state["last"]["archive"]["detail"]


@sc("SC-057-05")
def test_a_job_cut_off_waits_for_another_programs_and_isnt_lost(world, runner):
    with jobs._changing(world.data_dir) as state:
        state["running"] = {"id": "j_1", "kind": "clean", "args": {"dry_run": False}, "by": "clock", "asked_at": iso(now()), "tries": 0}
    with jobs.one_at_a_time(world.data_dir):
        runner.start()
        runner.add("pack")
        time.sleep(0.5)
        assert jobs.load(world.data_dir)["running"]["kind"] == "clean"
    until(lambda: last(world, "clean").get("ok") and last(world, "pack").get("ok"))


@sc("SC-057-05")
def test_one_bad_setting_or_time_stops_only_itself(world, runner, monkeypatch):
    monkeypatch.setenv("LASTSEEN_AUTO_COMPACT", "often")
    monkeypatch.setattr(jobs.reminders, "is_due", lambda *a: 1 / 0)
    with jobs._changing(world.data_dir) as state:
        state["waiting"] = [{"id": "j_1", "kind": "pack", "args": {}, "not_before": "soon", "tries": "many"}]
    runner.start()
    until(lambda: last(world, "pack").get("ok"))
    assert runner.ask("clean", {"dry_run": False})["dry_run"] is False and list(runner._warned) == ["when to remind"]


@sc("SC-057-06")
def test_an_end_that_cant_be_written_down_is_written_later(world, runner, monkeypatch):
    real, broken = jobs._changing, []

    def changing(data_dir):
        if threading.current_thread().name == "lastseen-jobs" and last(world, "pack") and len(broken) < 2:
            broken.append(1)
            raise OSError(28, "No space left on device")
        return real(data_dir)
    monkeypatch.setattr(jobs, "_changing", changing)
    runner.start()
    runner.add("pack")
    until(lambda: len(broken) == 2 and not jobs.load(world.data_dir)["running"])
    assert runner.ask("pack")["head"]


@sc("SC-057-04")
def test_a_button_hears_that_another_job_runs(world):
    with jobs.one_at_a_time(world.data_dir), pytest.raises(WorldBusyError, match="Another job is running"):
        jobs.do(world, "pack", wait=0)


@sc("SC-057-07")
def test_a_clock_that_was_ahead_doesnt_stop_nightly_work():
    assert jobs.nightly_due({"started_at": iso(now() + timedelta(days=900))}, now())
