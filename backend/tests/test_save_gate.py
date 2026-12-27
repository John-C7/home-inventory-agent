"""One save gate (spec 055): every save, from any program, takes both locks before it reads anything.

The programs here are real, separate processes on one data folder. No mocks of git, SQLite or the locks."""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from lastseen import service, worldrepo
from lastseen.agent_tools import execute_tool
from lastseen.errors import DomainError
from lastseen.lostmode import new_session
from lastseen.service import World
from lastseen.util import now
from lastseen.worldrepo import WorldRepo, WorldWriteError

from .conftest import build_room, git

sc = pytest.mark.scenario
BACKEND = Path(__file__).resolve().parents[1]


def program(*args: str, **kwargs) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(BACKEND), os.environ.get("PYTHONPATH")])),
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    return subprocess.Popen([sys.executable, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", env=env, cwd=BACKEND, **kwargs)


def worker(data: Path, steps: list, **plan) -> subprocess.Popen:
    """A separate program that has opened `data` and is about to do `steps` (see save_worker.py)."""
    p = program("-m", "tests.save_worker", str(data), json.dumps({"steps": steps, **plan}))
    first = p.stdout.readline()
    assert first.strip() == "READY", first + p.stderr.read()
    return p


def answers(p: subprocess.Popen, code: int = 0) -> list[dict]:
    out, err = p.communicate(timeout=120)
    assert p.returncode == code, err
    return json.loads(out) if code == 0 else []


def wait_for(path: Path) -> None:
    end = time.monotonic() + 30
    while not path.exists():
        assert time.monotonic() < end, f"{path.name} never came"
        time.sleep(0.01)


def sound(world: World) -> None:
    """What must hold after any mix of saves: a clean tree at HEAD, SQLite the same as a rebuild, no lock left."""
    world.sync_if_stale()
    assert git(world, "status", "--porcelain").strip() == ""
    assert world.store.head() == world.repo.head()
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    left = [p.name for p in (world.repo.root / ".git").rglob("*.lock") if p.name != "lastseen.lock"]
    assert left == [] and not (world.repo.root / ".git" / "lastseen.saving").exists()


@pytest.fixture
def home(world):
    """A small home in `world.data_dir`, which the other programs open too."""
    ids = build_room(world)
    world.create_item({"name": "Wallet", "category": "accessories", "location": ids["shelf"]})
    world.create_item({"name": "Keys", "category": "accessories", "location": ids["bag"]})
    yield world, ids
    world.store.close()


# ── nothing is lost ─────────────────────────────────────────────────────────

BOX = {"x": 0, "y": 0, "w": 4, "d": 3, "h": 2.5, "z": 0}
# (what the slow program does, where it is held after reading, what the other one saves meanwhile)
LOST = {
    "two new rooms": (["create_location", [{"name": "Attic", "kind": "room"}]], ["_unique", 1],
                      ["create_location", [{"name": "Cellar", "kind": "room"}]]),
    "several places, and a room": (["create_places", [[{"name": "Attic", "kind": "room"}]]], ["_unique", 1],
                                   ["create_location", [{"name": "Cellar", "kind": "room"}]]),
    "the plan, and a room": (["save_plan", [{"room-1": BOX}]], ["_validate_plan", 1],
                             ["create_location", [{"name": "Cellar", "kind": "room"}]]),
    "a note, and a move": (["update_item", ["wallet", {"notes": "brown"}]], ["_item", 1],
                           ["record_sighting", [{"item": "wallet", "location": "bag"}]]),
    "a home, and a note": (["set_homes", [["wallet"], "bag"]], ["_item", 1],
                           ["update_item", ["wallet", {"notes": "brown"}]]),
    "stock, and a note": (["adjust_stock", ["wallet", {"quantity": 3}]], ["_item", 1],
                          ["update_item", ["wallet", {"notes": "brown"}]]),
}


def facts(world: World) -> dict:
    wallet = world.store.item("wallet")
    return {"rooms": {l["name"] for l in world.locations.values() if l["kind"] == "room"},
            "drawn": bool(world.locations["room-1"].get("geometry")), "notes": wallet["notes"],
            "at": wallet["last_seen"]["location"], "home": wallet["home"],
            "stock": (wallet.get("inventory") or {}).get("quantity")}


@sc("SC-055-01")
@pytest.mark.parametrize("case", LOST)
def test_two_programs_saving_at_once_keep_both_changes(home, tmp_path, case):
    world, _ = home
    slow, held, quick = LOST[case]
    before = facts(world)
    one = worker(world.data_dir, [slow], pause=[*held, str(tmp_path)])
    two = worker(world.data_dir, [quick], start=str(tmp_path / "read"))   # it saves while the first is held
    second = answers(two)
    (tmp_path / "go").write_text("")
    first = answers(one)
    assert first[0]["ok"] and second[0]["ok"]
    world.sync_if_stale()
    after = facts(world)
    changed = {k for k in after if after[k] != before[k]}
    rooms = after["rooms"] - before["rooms"]
    assert (len(changed) if "rooms" not in changed else len(changed) - 1 + len(rooms)) == 2, (before, after)
    sound(world)


@sc("SC-055-02")
def test_many_programs_saving_at_once_lose_nothing(home, tmp_path):
    """Four programs, twelve saves each, all of them touching the same few files, plus the one this test runs in."""
    world, ids = home
    for n in range(4):
        world.create_item({"name": f"Thing {n}", "category": "other"})
    commits = int(git(world, "rev-list", "--count", "HEAD"))
    start = tmp_path / "start"
    procs = []
    for n in range(4):
        steps = []
        for k in range(3):
            steps += [["create_location", [{"name": f"Room {n}-{k}", "kind": "room"}]],
                      ["update_item", ["wallet", {["notes", "color", "brand", "model"][n]: f"{n}-{k}"}]],
                      ["record_sighting", [{"item": f"thing-{n}", "location": ids[["shelf", "ntop", "bag"][k]]}]],
                      ["record_uses", [{"items": [f"thing-{n}", "keys"]}]]]
        procs.append(worker(world.data_dir, steps, start=str(start)))
    start.write_text("")
    for k in range(4):
        world.create_list({"name": f"List {k}", "items": ["wallet", "keys"]})
    results = [answers(p) for p in procs]
    assert all(r["ok"] and r["commit"] for rows in results for r in rows)
    world.sync_if_stale()
    names = {l["name"] for l in world.locations.values()}
    assert {f"Room {n}-{k}" for n in range(4) for k in range(3)} <= names
    wallet = world.store.item("wallet")
    assert [wallet[f] for f in ("notes", "color", "brand", "model")] == ["0-2", "1-2", "2-2", "3-2"]
    assert all(world.store.item(f"thing-{n}")["last_seen"]["location"] == ids["bag"] for n in range(4))
    assert len(world.store.uses(item="keys")) == 12 and len(world.lists) == 4
    assert int(git(world, "rev-list", "--count", "HEAD")) == commits + 4 * 12 + 4
    sound(world)


@sc("SC-055-02")
def test_the_same_thing_done_in_two_programs_lands_once(home, tmp_path):
    """An undo pressed on two screens, and a journal imported twice: the second one finds it done."""
    world, ids = home
    seen = world.record_sighting({"item": "keys", "location": ids["shelf"]})["commit"]
    journal = "- 2026-10-04 08:10 · used wallet\n- 2026-10-04 09:10 · used keys"
    start = tmp_path / "start"
    procs = [worker(world.data_dir, [["undo_commit", [seen]], ["journal_apply", [journal]]], start=str(start)) for _ in range(2)]
    start.write_text("")
    one, two = (answers(p) for p in procs)
    assert sorted(r[0]["ok"] for r in (one, two)) == [False, True]
    world.sync_if_stale()
    assert [len(world.store.uses(item=i)) for i in ("wallet", "keys")] == [1, 1]
    assert world.store.item("keys")["last_seen"]["location"] == ids["bag"]
    sound(world)


@sc("SC-055-02")
def test_two_programs_starting_on_an_empty_folder_make_one_world(tmp_path):
    procs = [program("-m", "tests.save_worker", str(tmp_path / "new"),
                     json.dumps({"steps": [["create_location", [{"name": f"Room {n}", "kind": "room"}]]]})) for n in range(3)]
    for p in procs:
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0 and json.loads(out.splitlines()[-1])[0]["ok"], err
    world = World(tmp_path / "new")
    try:
        assert {l["name"] for l in world.locations.values()} == {"Home", "Elsewhere", "Room 0", "Room 1", "Room 2"}
        assert git(world, "log", "--format=%s").splitlines().count("world: init") == 1
        sound(world)
    finally:
        world.store.close()


# ── SQLite never skips a commit ─────────────────────────────────────────────

def by_hand(world: World, name: str) -> str:
    """A commit that reached git and not SQLite: another program stopped right after it, or someone ran git."""
    repo = WorldRepo(world.repo.root)
    doc = repo.read_yaml("items/keys.yaml") | {"notes": name}
    with repo.transaction("item: edit Keys (notes)") as tx:
        tx.write_yaml("items/keys.yaml", doc)
    return tx.sha


@sc("SC-055-03")
@pytest.mark.parametrize("save", ["use", "undo a use", "wash", "undo", "give up a search"])
def test_a_save_catches_up_before_it_marks_sqlite_up_to_date(home, save):
    world, ids = home
    use = world.record_uses({"items": ["wallet"]})["uses"][0]["id"]
    seen = world.record_sighting({"item": "wallet", "location": ids["bag"]})["commit"]
    session = new_session(now())
    world.lost_stop("wallet", {"session": session, "result": "not_here", "location": ids["ntop"]})
    missed = by_hand(world, "from another program")
    {"use": lambda: world.record_uses({"items": ["wallet"]}), "undo a use": lambda: world.retract_use(use),
     "wash": lambda: world.record_washes({"items": ["wallet"]}), "undo": lambda: world.undo_commit(seen),
     "give up a search": lambda: world.lost_end("wallet", {"session": session})}[save]()
    assert world.store.item("keys")["notes"] == "from another program" and world.store.commit(missed)
    sound(world)


@sc("SC-055-03")
def test_a_commit_made_by_hand_during_a_save_is_not_skipped(home, monkeypatch):
    """git run by hand takes no lock of ours, so it can land between a save's catch-up and its commit."""
    world, _ = home
    real = World._item
    done = []

    def then_by_hand(self, *args, **kwargs):
        out = real(self, *args, **kwargs)
        if not done:
            done.append(True)
            head = git(world, "rev-parse", "HEAD").strip()
            tree = git(world, "rev-parse", "HEAD^{tree}").strip()
            git(world, "update-ref", "HEAD", git(world, "commit-tree", tree, "-p", head, "-m", "by hand").strip())
        return out

    monkeypatch.setattr(World, "_item", then_by_hand)
    world.record_uses({"items": ["wallet"]})
    assert "by hand" in [c["subject"] for c in world.store.all_commits()]
    assert len(world.store.uses(item="wallet")) == 1
    sound(world)


@sc("SC-055-03")
def test_a_rebuild_that_fails_after_a_gap_is_made_up_for_later(home, monkeypatch):
    world, _ = home
    real = World._index_commit
    monkeypatch.setattr(World, "_index_commit", lambda self, sha, parent=None: real(self, sha, "0" * 40))
    world.repo.on_commit = world._index_commit

    def fails(self):
        raise RuntimeError("no power")
    with monkeypatch.context() as m:
        m.setattr(World, "rebuild", fails)
        with pytest.raises(RuntimeError):
            world.record_uses({"items": ["wallet"]})
    assert world.store.head() is None                    # it doesn't claim to be up to date
    assert world.sync_if_stale() and len(world.store.uses(item="wallet")) == 1
    sound(world)


# ── a save cut off partway ──────────────────────────────────────────────────

@sc("SC-055-04")
@pytest.mark.parametrize("where", ["files", "half-line", "index", "commit", "copy"])
def test_a_program_that_dies_mid_save_harms_nobody(home, where):
    """Another program is killed at each point of a save, while this one stays open and saves next to the same files."""
    world, ids = home
    world.record_sighting({"item": "keys", "location": ids["bag"]})          # today's log exists already
    step = (["lend", [{"item": "wallet", "person": "Priya"}]] if where == "copy" else
            ["record_sighting", [{"item": "wallet", "location": ids["ntop"], "note": "cut off"}]])
    answers(worker(world.data_dir, [step], die=where), code=9)
    committed = where in ("commit", "copy")

    world.record_sighting({"item": "keys", "location": ids["shelf"]})        # the very next save, no restart
    log = "".join(p.read_text(encoding="utf-8") for p in (world.repo.root / "sightings").rglob("*.jsonl"))
    assert all(json.loads(line) for line in log.splitlines())
    recovered = [p for p in (world.data_dir / "recovered").rglob("*") if p.is_file()]
    if committed:                            # it was saved: it's there, whole
        at = world.store.item("wallet")["last_seen"]["location"]
        assert at == ("priya" if where == "copy" else ids["ntop"]) and recovered == []
        assert len(world.store.loans(open_only=True)) == (where == "copy")
    else:                                    # it wasn't: nothing of it is, and a copy was kept
        assert world.store.item("wallet")["last_seen"]["location"] == ids["shelf"] and "cut off" not in log
        assert any("items" in p.parts and p.name == "wallet.yaml" for p in recovered)
    sound(world)


@sc("SC-055-04")
def test_a_failed_save_leaves_a_lock_that_isnt_ours_alone(home):
    """Someone's own git holds the index: the save is refused and put back, their lock stays, and the next save works."""
    world, ids = home
    lock = world.repo.root / ".git" / "index.lock"
    lock.write_text("")
    for _ in range(2):
        with pytest.raises(WorldWriteError):
            world.record_sighting({"item": "wallet", "location": ids["bag"]})
        assert lock.exists()
    lock.unlink()
    world.record_sighting({"item": "wallet", "location": ids["bag"]})
    sound(world)


@sc("SC-055-04")
def test_a_failed_save_doesnt_blame_a_git_that_runs_later(home):
    """After a refused save, the owner edits a file and commits it by hand, slowly. Their lock and their edit are theirs."""
    world, ids = home
    lock = world.repo.root / ".git" / "index.lock"
    lock.write_text("")
    with pytest.raises(WorldWriteError):
        world.record_sighting({"item": "wallet", "location": ids["bag"]})
    lock.unlink()
    time.sleep(0.05)
    lock.write_text("")
    keys = world.repo.root / "items" / "keys.yaml"
    keys.write_text(keys.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8")
    with pytest.raises(WorldWriteError):
        world.record_sighting({"item": "wallet", "location": ids["bag"]})
    assert lock.exists() and keys.read_text(encoding="utf-8").endswith("# mine\n")
    lock.unlink()


@sc("SC-055-04")
def test_a_commit_that_landed_is_never_put_back(home, monkeypatch):
    """Windows: a virus scanner holds the mark for a moment, so it can't be deleted right after the commit."""
    world, _ = home
    real, held = Path.unlink, []

    def unlink(self, *args, **kwargs):
        if self.name == "lastseen.saving" and not held:
            held.append(self)
            raise PermissionError(13, "in use")
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "unlink", unlink)
    assert world.create_location({"name": "Attic", "kind": "room"})["commit"] == world.repo.head()
    world.create_location({"name": "Cellar", "kind": "room"})
    assert held and {"attic", "cellar"} <= set(world.locations)
    sound(world)


@sc("SC-055-04")
def test_a_commit_that_git_calls_a_failure_is_kept(home, monkeypatch):
    """git moves HEAD first and writes its index after. When that last step fails, it reports an error for a saved commit."""
    world, _ = home
    real = WorldRepo.git

    def git_fails_late(self, *args, **kwargs):
        out = real(self, *args, **kwargs)
        if args[0] == "commit":
            raise subprocess.CalledProcessError(128, args, "", "fatal: unable to write new index file")
        return out
    monkeypatch.setattr(WorldRepo, "git", git_fails_late)
    assert world.create_location({"name": "Attic", "kind": "room"})["commit"] == world.repo.head()
    monkeypatch.undo()
    assert "attic" in world.locations
    sound(world)


# ── waiting, and forgetting ─────────────────────────────────────────────────

HOLD = """
import pathlib, sys
from lastseen.worldrepo import WorldRepo
with WorldRepo(pathlib.Path(sys.argv[1])).file_lock():
    print("LOCKED", flush=True)
    sys.stdin.readline()
"""


@sc("SC-055-05")
def test_a_stuck_program_doesnt_block_saves_for_good(home, monkeypatch):
    world, ids = home
    head = world.repo.head()
    p = program("-c", HOLD, str(world.repo.root))
    assert p.stdout.readline().strip() == "LOCKED"
    try:
        monkeypatch.setattr(worldrepo, "_FILE_LOCK_TIMEOUT_S", 0.3)
        with pytest.raises(WorldWriteError, match="busy with another save"):
            world.record_sighting({"item": "wallet", "location": ids["bag"]})
        assert world.item_detail("wallet")["name"] == "Wallet"               # reading goes on
        assert world.repo.head() == head
        monkeypatch.setattr(worldrepo, "_FILE_LOCK_TIMEOUT_S", 30.0)
        waited = []
        t = threading.Thread(target=lambda: waited.append(world.record_sighting({"item": "wallet", "location": ids["bag"]})))
        t.start()
        time.sleep(0.3)
        assert not waited
        p.kill()                                                             # its lock goes with it
        t.join(20)
        assert waited and world.repo.head() == waited[0]["commit"]
    finally:
        p.kill()
        p.communicate()
    sound(world)


HOLD_AFTER_COMMIT = """
import pathlib, sys
from lastseen.worldrepo import WorldRepo
repo = WorldRepo(pathlib.Path(sys.argv[1]))
with repo.file_lock():
    with repo.transaction("item: edit Keys (notes)") as tx:
        tx.write_yaml("items/keys.yaml", repo.read_yaml("items/keys.yaml") | {"notes": "saved, then stuck"})
    print("LOCKED", flush=True)
    sys.stdin.readline()
"""


@sc("SC-055-05")
def test_reading_goes_on_next_to_a_program_that_saved_and_got_stuck(home, monkeypatch):
    world, _ = home
    monkeypatch.setattr(service, "READ_WAIT_S", 0.3)
    p = program("-c", HOLD_AFTER_COMMIT, str(world.repo.root))
    try:
        assert p.stdout.readline().strip() == "LOCKED"
        assert world.location_tree() and world.store.item("keys")["notes"] == ""     # what it knew before
        t0 = time.monotonic()
        readers = [threading.Thread(target=world.location_tree) for _ in range(6)]
        for t in readers:
            t.start()
        for t in readers:
            t.join(20)
        assert time.monotonic() - t0 < 1.0                                           # they don't queue for it in turn
        old = execute_tool(world, "preview_inventory_action", {"action": "set_stock", "item": "keys", "quantity": 2})
    finally:
        p.kill()
        p.communicate()
    time.sleep(0.3)
    assert world.location_tree() and world.store.item("keys")["notes"] == "saved, then stuck"
    with pytest.raises(DomainError, match="preview again"):                          # made from what it knew before
        execute_tool(world, "apply_inventory_action", {"token": old["token"]})
    sound(world)


@sc("SC-055-05")
def test_the_limit_is_one_limit_however_many_saves_wait(home, monkeypatch):
    world, ids = home
    p = program("-c", HOLD, str(world.repo.root))
    try:
        assert p.stdout.readline().strip() == "LOCKED"
        monkeypatch.setattr(worldrepo, "_FILE_LOCK_TIMEOUT_S", 1.0)
        waited = []

        def save():
            t0 = time.monotonic()
            with pytest.raises(WorldWriteError):
                world.record_sighting({"item": "wallet", "location": ids["bag"]})
            waited.append(time.monotonic() - t0)
        threads = [threading.Thread(target=save) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        assert len(waited) == 5 and max(waited) < 2.5, waited
    finally:
        p.kill()
        p.communicate()
    sound(world)


@sc("SC-055-05")
def test_a_busy_save_can_be_tried_again(home, monkeypatch):
    """The assistant's preview is still good after "try again", and a journal says which lines are in."""
    world, _ = home
    token = execute_tool(world, "preview_inventory_action", {"action": "set_stock", "item": "wallet", "quantity": 2})["token"]

    def busy(*_a, **_k):
        raise worldrepo.WorldBusyError()
    with monkeypatch.context() as m:
        m.setattr(World, "saving", busy)
        with pytest.raises(worldrepo.WorldBusyError):
            execute_tool(world, "apply_inventory_action", {"token": token})
    assert execute_tool(world, "apply_inventory_action", {"token": token})["applied"]

    real, calls = World.quick, []

    def second_is_busy(self, *args, **kwargs):
        calls.append(1)
        return real(self, *args, **kwargs) if len(calls) < 2 else busy()
    monkeypatch.setattr(World, "quick", second_is_busy)
    out = world.journal_apply("- 2026-10-04 08:10 · used wallet\n- 2026-10-04 09:10 · used keys")
    assert out["count"] == 1 and "busy" in out["stopped"]["problems"][0]


@sc("SC-055-05")
def test_a_program_that_saves_nonstop_lets_the_others_in(home, tmp_path):
    """A long import in one program must not keep the dashboard waiting: a save gets in between two of its saves."""
    world, ids = home
    start = tmp_path / "start"
    steps = [["record_check", [{"item": "keys", "location": ids["ntop"]}]]] * 60
    busy = [worker(world.data_dir, steps, start=str(start)) for _ in range(2)]
    start.write_text("")
    head = world.repo.head()
    while world.repo.head() == head:
        time.sleep(0.01)
    for n in range(4):
        world.create_location({"name": f"Shed {n}", "kind": "room"})
    for p in busy:
        answers(p)
    order = git(world, "log", "--reverse", "--format=%H %s").splitlines()
    at = [n for n, line in enumerate(order) if "Shed" in line]
    assert len(at) == 4 and max(b - a for a, b in zip(at, at[1:])) <= 12, at    # it came round, not at the very end
    sound(world)


@sc("SC-055-05")
def test_the_api_says_who_is_busy(client, monkeypatch):
    def busy(*_a, **_k):
        raise worldrepo.WorldBusyError()
    monkeypatch.setattr(client.app.state.world, "record_sighting", busy)
    res = client.post("/api/sightings", json={"item": "airpods-pro", "location": "bag"})
    assert res.status_code == 503 and res.json()["error"] == "busy" and "try again" in res.json()["detail"]


@sc("SC-055-06")
def test_a_save_outside_the_gate_is_refused(home):
    world, _ = home
    head = world.repo.head()
    with pytest.raises(RuntimeError, match="@saves"):
        with world.repo.transaction("place: a shortcut") as tx:
            tx.write_text("README.md", "x\n")
    refused = []

    def other_thread():                      # being inside the gate counts for the thread that is, not for others
        try:
            with world.repo.transaction("place: a shortcut") as tx:
                tx.write_text("README.md", "x\n")
        except RuntimeError as exc:
            refused.append(exc)
    with world.saving():
        t = threading.Thread(target=other_thread)
        t.start()
        t.join(20)
    assert len(refused) == 1 and world.repo.head() == head
    sound(world)


# ── the three programs people run ───────────────────────────────────────────

@sc("SC-055-07")
def test_the_dashboard_an_assistant_and_the_command_line_together(home, tmp_path):
    """`lastseen serve`, `lastseen mcp` and `lastseen journal --apply`, started the way they're started for real."""
    import httpx
    world, ids = home
    data = str(world.data_dir)
    api = program("-c", "import sys, uvicorn; from lastseen.api import create_app;"
                        "uvicorn.run(create_app(sys.argv[1]), host='127.0.0.1', port=0)", data)
    mcp = program("-m", "lastseen.cli", "--data", data, "mcp")
    days = [f"- 2026-10-{d:02} 08:10 · used keys" for d in range(1, 9)]
    (tmp_path / "journal.md").write_text("\n".join(days), encoding="utf-8")
    try:
        port = None
        for line in api.stderr:
            if found := re.search(r"http://127\.0\.0\.1:(\d+)", line):
                port = found[1]
                break
        assert port, "the API server didn't start"
        threading.Thread(target=api.stderr.read, daemon=True).start()        # keep its log from filling the pipe
        dashboard = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-Lastseen": "1"}, timeout=60)

        def ask(tool: str, arguments: dict) -> dict:
            mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                        "params": {"name": tool, "arguments": arguments}}) + "\n")
            mcp.stdin.flush()
            return json.loads(mcp.stdout.readline())["result"]["structuredContent"]

        applied = []

        def assistant():
            for n in range(1, 6):
                while True:                  # "Inventory changed since preview": it previews again, as told
                    token = ask("preview_inventory_action", {"action": "set_stock", "item": "wallet", "quantity": n})["token"]
                    out = ask("apply_inventory_action", {"token": token, "client_name": "claude"})
                    if out.get("applied"):
                        applied.append(out["commit"])
                        break
                    assert out["error"] == "stale_preview", out

        cli = program("-m", "lastseen.cli", "--data", data, "journal", str(tmp_path / "journal.md"), "--apply")
        talk = threading.Thread(target=assistant)
        talk.start()
        codes = []
        for n in range(8):
            codes.append(dashboard.post("/api/locations", json={"name": f"Room A{n}", "kind": "room"}).status_code)
            codes.append(dashboard.patch("/api/items/wallet", json={"notes": f"note {n}"}).status_code)
        talk.join(90)
        out, err = cli.communicate(timeout=90)
        assert cli.returncode == 0, err
        assert codes == [201, 200] * 8 and len(applied) == 5
        # what each program shows right away includes what the others saved
        seen = dashboard.get("/api/items/wallet").json()
        assert seen["notes"] == "note 7" and seen["inventory"]["quantity"] == 5
        assert ask("locate_item", {"query": "wallet"})
    finally:
        for p in (api, mcp):
            p.kill()
            p.communicate()
    world.sync_if_stale()
    assert {f"Room A{n}" for n in range(8)} <= {l["name"] for l in world.locations.values()}
    assert len(world.store.uses(item="keys")) == 8
    sound(world)
