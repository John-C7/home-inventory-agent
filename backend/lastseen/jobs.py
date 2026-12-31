"""Slow work, away from saving (spec 057, ADR-0029).

Packing, pushing, cleaning up and reminders are jobs. One worker inside the API server does one at a time, each with a time
limit. What waits, what runs and how each kind went last are in `data/config/jobs.json`, so they survive a restart.

A job is asked for by you (a button, which waits a moment for the answer) or by the clock (`_due`). A job of the clock's that
fails is tried again later. One of yours tells you, and leaves trying again to you.

The command line does the same work without the worker, through `do`. `data/.jobs.lock` keeps programs to one job at a time
between them, so a clean-up never pulls files away from a backup.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from . import nightly, reminders, sync
from .errors import DomainError
from .proc import Stopped, TookTooLong, time_limit
from .safefile import locked, read_text, read_to_change, settings_lock, write_atomic
from .util import iso, now, parse_dt
from .worldrepo import WorldBusyError, WorldWriteError

log = logging.getLogger("lastseen.jobs")

TICK_S = 20.0               # how often the clock is looked at
ANSWER_S = 20.0             # how long a button waits for its job before it says "still running"
BUSY_S = 60                 # another program is doing a job: look again after this
RETRY_MIN = (5, 30, 120)    # minutes until the clock's job is tried again
NIGHT_HOUR = 3              # nightly work is due from this hour, or as soon as lastseen starts after it
PACK_EVERY = 250            # changes; LASTSEEN_AUTO_COMPACT sets another number, 0 turns it off


@dataclass(frozen=True)
class Kind:
    label: str
    run: Callable[[Any, dict], dict]
    limit_s: float
    again: bool = True              # if lastseen was closed or stopped halfway, start it again
    brief: Callable[[dict], str] = lambda _r: "Done."
    keep: Callable[[dict], dict] = lambda _r: {}        # what Settings needs of the result


def _clean(r: dict) -> str:
    n = r["orphan_count"]
    return f"{'Found' if r['dry_run'] else 'Removed'} {n} unused photo{'' if n == 1 else 's'}."


def _archived(r: dict) -> str:
    if r["squashed"] and not r["space_freed"]:
        return "Bundled and squashed. The old objects still take up space until the next squash."
    return "Bundled and squashed." if r["squashed"] else "Bundled."


def _pushed(r: dict) -> str:
    return "Tried it without sending." if r.get("dry_run") else f"Sent to the branch {r['pushed_branch']}."


def _backed_up(r: dict) -> str:
    gone = len(r["missing"])
    return (f"{r['items']} things and {r['photos']} photos are safe." if r["new"] else "Nothing changed since the last one.") + (
        f" {gone} photo{' is' if gone == 1 else 's are'} missing or damaged on this computer and couldn't be backed up." if gone else "")


KINDS: dict[str, Kind] = {
    "backup": Kind("Back up", lambda w, a: nightly.back_up(w, load(w.data_dir)["last"]), 3600, brief=_backed_up,
                   keep=lambda r: {"missing": len(r["missing"])}),
    "test": Kind("Test the backup", lambda w, a: nightly.test_restore(w), 3600,
                 brief=lambda r: f"It restores: {r['counts']['items']} things and {r['blobs']} photos." + (
                     f" {r['missing']} missing or damaged on this computer aren't in it." if r["missing"] else "")),
    "pack": Kind("Pack the history", lambda w, a: w.compact_storage(), 600,
                 brief=lambda r: f"Packed {r['after']['packed_objects']} objects."),
    "push": Kind("Push to the backup remote", lambda w, a: sync.sync_push(w, dry_run=a.get("dry_run", False),
                                                                          ask=a.get("ask", False)), 600, brief=_pushed),
    "clean": Kind("Clean up unused photos", lambda w, a: w.prune_orphan_blobs(dry_run=a.get("dry_run", True)), 300, brief=_clean),
    "archive": Kind("Bundle the history", lambda w, a: w.archive_history(Path(a["out"]) if a.get("out") else None,
                                                                         squash=a.get("squash", False)), 1800, again=False,
                    brief=_archived),
    "remind": Kind("Send reminders", lambda w, a: reminders.dispatch_reminders(w), 120,
                   brief=lambda r: "Sent." if r["delivered"] else "Nothing new to send."),
}


def jobs_path(data_dir: Path) -> Path:
    return Path(data_dir) / "config" / "jobs.json"


def _tidy(raw: Any) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    waiting = raw.get("waiting") if isinstance(raw.get("waiting"), list) else []
    running, last = raw.get("running"), raw.get("last")

    def ok(j) -> bool:
        return isinstance(j, dict) and j.get("kind") in KINDS and isinstance(j.get("id"), str) and isinstance(j.get("args", {}), dict)

    def whole(j: dict) -> dict:
        tries = j.get("tries")
        return j | {"args": j.get("args") or {}, "by": "you" if j.get("by") == "you" else "clock",
                    "tries": tries if isinstance(tries, int) and tries >= 0 else 0, "not_before": _time(j.get("not_before"))}
    return {"waiting": [whole(j) for j in waiting if ok(j)], "running": whole(running) if ok(running) else None,
            "last": {k: v for k, v in last.items() if k in KINDS and isinstance(v, dict)} if isinstance(last, dict) else {}}


def _time(value: Any) -> str | None:
    try:
        parse_dt(value)
        return value
    except (TypeError, ValueError, AttributeError):
        return None


def load(data_dir: Path) -> dict:
    try:
        return _tidy(json.loads(read_text(jobs_path(data_dir))))
    except (OSError, ValueError):
        return _tidy(None)


@contextmanager
def _changing(data_dir: Path) -> Iterator[dict]:
    with settings_lock(data_dir):
        state = _tidy(read_to_change(jobs_path(data_dir)))
        yield state
        write_atomic(jobs_path(data_dir), (json.dumps(state, indent=1, sort_keys=True) + "\n").encode("utf-8"))


class AnotherJobError(WorldBusyError):
    def __init__(self) -> None:
        RuntimeError.__init__(self, "Another job is running, like packing or a backup. Nothing was started: try again when it's done.")


@contextmanager
def one_at_a_time(data_dir: Path, wait: float = 5.0) -> Iterator[None]:
    """Held by whoever does a job, whichever program that is."""
    lock = locked(Path(data_dir) / ".jobs.lock", wait=wait)
    try:
        lock.__enter__()
    except WorldBusyError:
        raise AnotherJobError() from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


def plain(exc: BaseException) -> str:
    """Why a job failed, without a password that a remote's address may hold."""
    text = exc.detail if isinstance(exc, DomainError) else str(exc) or type(exc).__name__
    return sync.mask_sign_in(text)[:500]


def do(world, kind: str, args: dict | None = None, *, stop: Callable[[], bool] = lambda: False, wait: float = 5.0) -> dict:
    """Do a job here and now, within its time limit, and note how it went. `WorldBusyError` if another one is running."""
    args, job = args or {}, KINDS[kind]
    with one_at_a_time(world.data_dir, wait):
        started = now()
        note = {"started_at": iso(started), "ok": False, "detail": "", "commits": world.store.count("commits")}
        try:
            with time_limit(job.limit_s, stop):
                result = job.run(world, args)
            note |= {"ok": True, "detail": job.brief(result), **job.keep(result)}
            return result
        except Stopped:
            note = None
            raise
        except TookTooLong:
            note["detail"] = f"It took longer than {job.limit_s / 60:g} minutes and was stopped."
            raise DomainError(504, "job_too_slow", f"{job.label}: {note['detail']}") from None
        except Exception as exc:
            note |= {"detail": plain(exc), "code": getattr(exc, "code", None)}
            raise
        finally:
            if note is not None and not args.get("dry_run"):
                _note(world.data_dir, kind, note | {"finished_at": iso(now())})


def _note(data_dir: Path, kind: str, note: dict) -> None:
    try:
        with _changing(data_dir) as state:
            before = state["last"].get(kind) or {}
            commits, worked, found = note.pop("commits"), note["ok"], note.pop("code", None) == nightly.DAMAGED
            # Damage a test found stays known until a test passes, whatever goes wrong in between.
            damage = {} if worked else {"damaged": True, "damage": note["detail"]} if found else {
                k: before[k] for k in ("damaged", "damage") if k in before}
            # When it last worked, and at how many changes, outlives the failures since.
            state["last"][kind] = note | damage | {
                "last_ok_at": note["finished_at"] if worked else before.get("last_ok_at"),
                "commits_ok": commits if worked else before.get("commits_ok"),
                "failures": 0 if worked else int(before.get("failures") or 0) + 1}
    except (OSError, WorldWriteError) as exc:       # the work is done: not being able to note it doesn't undo it
        log.warning("Couldn't note how the job %s went: %s", kind, exc)


def _cut_off(state: dict, job: dict) -> None:
    """Say that a job was stopped halfway and won't start again by itself."""
    state["last"][job["kind"]] = (state["last"].get(job["kind"]) or {}) | {
        "ok": False, "finished_at": iso(now()), "started_at": job.get("started_at"),
        "detail": "lastseen stopped while this was running. Start it again if you still want it."}


def _number(text: str, otherwise: int) -> int:
    if text.strip().lower() in ("off", "no", "false", "never"):
        return 0
    try:
        return int(text)
    except ValueError:
        return otherwise


class JobRunner:
    """The worker inside the API server. Until `start`, a button's job is simply done on the spot."""

    def __init__(self, world) -> None:
        self.world = world
        self._stop, self._wake = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None
        self._answers: dict[str, dict] = {}         # jobs someone in this program waits for: {id: {"done": Event, …}}
        self._started_at = now()
        self._warned: dict[str, str] = {}           # {step: the problem it had last time}
        self._picked_up = False                     # has the job that was running last time been dealt with?
        self._unnoted: dict | None = None           # a job that ended while its end couldn't be written down

    # ── asking ──────────────────────────────────────────────────────────────
    def ask(self, kind: str, args: dict | None = None, wait: float = ANSWER_S) -> dict:
        """Someone pressed a button: the job's result, or `{"job": …}` when it's still going after `wait` seconds."""
        args = args or {}
        if not (self._thread and self._thread.is_alive()):
            return do(self.world, kind, args)
        answer: dict = {"done": threading.Event()}
        job = self._add(kind, args, "you", answer)
        if not answer["done"].wait(wait):
            self._answers.pop(job["id"], None)
            return {"job": self._view(job)}
        if "error" in answer:
            raise answer["error"]
        return answer["result"]

    def add(self, kind: str) -> None:
        """Do it when there's time. Nobody waits for it, so it's tried again if it fails."""
        if self._thread and self._thread.is_alive():
            self._add(kind, {}, "clock")

    def _add(self, kind: str, args: dict, by: str, answer: dict | None = None) -> dict:
        job = {"id": f"j_{secrets.token_hex(4)}", "kind": kind, "args": args, "by": by, "asked_at": iso(now()), "tries": 0}
        if answer is not None:
            self._answers[job["id"]] = answer
        with _changing(self.world.data_dir) as state:
            state["waiting"].append(job)
        self._wake.set()
        return job

    @staticmethod
    def _view(job: dict | None) -> dict | None:
        if not job:
            return None
        return {k: job.get(k) for k in ("id", "kind", "by", "asked_at", "started_at", "not_before", "tries")} | {
            "label": KINDS[job["kind"]].label}

    def status(self) -> dict:
        state, alive = load(self.world.data_dir), bool(self._thread and self._thread.is_alive())
        kinds = []
        for name, kind in KINDS.items():
            last = state["last"].get(name)
            kinds.append({"kind": name, "label": kind.label, "last": last and {
                k: last.get(k) for k in ("ok", "detail", "started_at", "finished_at", "last_ok_at", "failures")}})
        return {"worker": alive, "running": self._view(state["running"]),
                "waiting": [self._view(j) for j in state["waiting"]], "kinds": kinds}

    # ── the worker ──────────────────────────────────────────────────────────
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._started_at = now()
        self._thread = threading.Thread(target=self._run, name="lastseen-jobs", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 8.0) -> None:
        """A running git is told to stop too. What it was doing is started again next time, if that's safe."""
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout)
        self._thread = None
        for answer in list(self._answers.values()):
            answer.setdefault("error", DomainError(503, "stopping", "lastseen is closing."))
            answer["done"].set()

    def _run(self) -> None:
        self._picked_up = False
        while not self._stop.is_set():
            self._picked_up = self._picked_up or bool(self._safely("pick up", self._pick_up))
            self._safely("note", self._note_end)
            self._safely("clock", self._clock)
            if not self._safely("next", self._next):
                self._wake.wait(self._safely("nap", self._nap) or TICK_S)
                self._wake.clear()

    def _safely(self, name: str, step: Callable[[], Any]) -> Any:
        """The worker outlives a full disk or a settings file that's in use. It says so once, not every 20 seconds."""
        try:
            out = step()
            self._warned.pop(name, None)
            return out
        except Exception as exc:  # noqa: BLE001
            if self._warned.get(name) != repr(exc):
                log.warning("The job worker had a problem (%s) and goes on: %s", name, exc)
                self._warned[name] = repr(exc)
            return None

    def _nap(self) -> float:
        state = load(self.world.data_dir)
        if not self._picked_up and state["running"]:
            return 1.0
        times = [parse_dt(j["not_before"]) for j in state["waiting"] if j["not_before"]]
        soonest = min(((t - now()).total_seconds() for t in times), default=TICK_S)
        return min(TICK_S, max(0.2, soonest))

    def _pick_up(self) -> bool:
        """A job that was running when lastseen stopped. False while another program is doing one: look again soon."""
        if not load(self.world.data_dir)["running"]:
            return True
        try:
            with one_at_a_time(self.world.data_dir, wait=0), _changing(self.world.data_dir) as state:
                job, state["running"] = state["running"], None
                if job and KINDS[job["kind"]].again and job["tries"] < len(RETRY_MIN):
                    state["waiting"].insert(0, job | {"tries": job["tries"] + 1, "not_before": None})
                elif job:
                    _cut_off(state, job)
                return True
        except WorldBusyError:
            return False

    def _note_end(self) -> None:
        """No job runs now. If the last one's end couldn't be written down, it still shows as running: write it now."""
        if (ended := self._unnoted) is None:
            return
        with _changing(self.world.data_dir) as state:
            if state["running"] and state["running"]["id"] == ended["job"]["id"]:
                state["running"] = None
                if ended["later"]:
                    state["waiting"].append(ended["job"] | ended["later"])
                if ended["cut_off"]:
                    _cut_off(state, ended["job"])
        self._unnoted = None

    def _next(self) -> bool:
        """Do the first job whose time has come. True if there was one."""
        if not self._picked_up or self._unnoted or not self._ready(load(self.world.data_dir)):
            return False
        with _changing(self.world.data_dir) as state:
            t, job = now(), self._ready(state)
            if not job:
                return False
            state["waiting"] = [j for j in state["waiting"] if j["id"] != job["id"]]
            job = state["running"] = job | {"started_at": iso(t)}
        answer, later, error, result, cut_off = self._answers.pop(job["id"], None), None, None, None, False
        try:
            result = do(self.world, job["kind"], job["args"], stop=self._stop.is_set)
        except WorldBusyError as exc:                           # another program is doing one
            error = exc
            if answer is None:                                  # nobody to tell, so wait for it
                later = {"not_before": iso(now() + timedelta(seconds=BUSY_S))}
        except Stopped:
            error = DomainError(503, "stopping", "lastseen is closing.")
            later = {"not_before": None} if KINDS[job["kind"]].again else None
            cut_off = later is None
        except Exception as exc:  # noqa: BLE001
            error = exc
            log.warning("The job %s failed: %s", job["kind"], plain(exc))
            refused = isinstance(exc, DomainError) and exc.status < 500     # it would be refused again
            if job["by"] == "clock" and not refused and job["tries"] < len(RETRY_MIN):
                later = {"tries": job["tries"] + 1, "not_before": iso(now() + timedelta(minutes=RETRY_MIN[job["tries"]]))}
        if answer is not None:
            answer.update({"error": error} if error else {"result": result})
            answer["done"].set()
        self._unnoted = {"job": job, "later": later, "cut_off": cut_off}
        self._note_end()
        return True

    @staticmethod
    def _ready(state: dict) -> dict | None:
        t = now()
        return next((j for j in state["waiting"] if not j["not_before"] or parse_dt(j["not_before"]) <= t), None)

    # ── the clock ───────────────────────────────────────────────────────────
    def _clock(self) -> None:
        state = load(self.world.data_dir)
        asked = {j["kind"] for j in (*state["waiting"], state["running"]) if j}
        for kind in KINDS:                  # one by one: a setting that makes no sense stops only its own job
            if kind not in asked and self._safely(f"when to {kind}", lambda k=kind: self._due(k, state["last"])):
                self._add(kind, {"dry_run": False} if kind == "clean" else {}, "clock")

    def _due(self, kind: str, all_last: dict) -> bool:
        last = all_last.get(kind) or {}
        if kind in ("backup", "test"):
            return nightly_due(last, now()) and nightly.due(self.world.data_dir, kind, all_last)
        if kind == "pack":
            every = _number(os.environ.get("LASTSEEN_AUTO_COMPACT", ""), PACK_EVERY)
            commits, since = self.world.store.count("commits"), int(last.get("commits_ok") or 0)
            # Fewer than last time: the history was squashed. A failure waits for its night like the rest.
            return every > 0 and (commits - since if commits >= since else commits) >= every and self._not_tonight_yet(last)
        if kind == "push":
            status = sync.sync_status(self.world)
            return bool(status["configured"] and status["auto_push_on_compact"] and not status["up_to_date"]
                        and nightly_due(last, now()))
        if kind == "remind":
            return reminders.is_due(self.world.data_dir, last, self._started_at)
        if kind == "clean":                 # by itself only on a server, where nobody can ask for it and space is counted (spec 065)
            return getattr(self.world, "hosted", False) and nightly_due(last, now())
        return False

    @staticmethod
    def _not_tonight_yet(last: dict) -> bool:
        return bool(last.get("ok", True)) or nightly_due(last, now())


def last_night(t: datetime) -> datetime:
    """The latest time nightly work became due."""
    t = t.astimezone()
    tonight = t.replace(hour=NIGHT_HOUR, minute=0, second=0, microsecond=0)
    return tonight if tonight <= t else tonight - timedelta(days=1)


def nightly_due(last: dict, t: datetime) -> bool:
    """Not run since the last night began. A night the computer was off is made up for at the next start."""
    try:
        ran = parse_dt(last["started_at"])
        return ran < last_night(t) or ran > t + timedelta(hours=1)      # "in the future": the clock was wrong then
    except (KeyError, TypeError, ValueError):
        return True
