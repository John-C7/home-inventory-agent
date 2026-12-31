"""The world repo: a private git repository that is the source of truth (spec 003).

Every change is written as files and committed in one transaction. If anything fails, the files
are restored to what they were, so the working tree never drifts from HEAD. Reads of history
(versions, blobs, diffs) go straight to git.

Commit messages are structured (spec 020) so the history reads well in plain `git log` too:

    event: Office by car (5 items)              ← subject: "<verb>: <what>"

    - Wallet: Hall › Entry table › Key bowl → Bag   ← body: one line per object, when there's more than one
    - MacBook charger: Room 1 › Desk → Office

    Kind: event                                  ← trailers: `git log --format='%(trailers:key=Kind)'`
    Event: e_20261001T081500_3fa2c1
    Items: macbook-charger, wallet
"""
from __future__ import annotations

import errno
import json
import os
import re
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator

import yaml

from . import proc as procs
from .util import iso, now

if os.name == "nt":
    import msvcrt
    fcntl = None
else:
    import fcntl
    msvcrt = None

_THREAD_FILE_LOCKS = threading.local()
_FILE_LOCK_TIMEOUT_S = 30.0     # how long a save waits for another program's
_TAKEN = (errno.EACCES, errno.EAGAIN, errno.EDEADLK)    # what the system says when someone else has the lock
_GIT_FINISH_S = 5.0             # how long a git that outlived its program gets to finish

GIT_IDENTITY = ["-c", "user.name=lastseen", "-c", "user.email=lastseen@localhost",
                "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                "-c", "core.autocrlf=false", "-c", "core.quotepath=false",
                "-c", "core.symlinks=false"]          # a link in someone's backup must never lead out of the home (spec 065)


SAFE_REV = re.compile(r"[0-9a-f]{7,64}")      # 40 characters, or 64 where git makes SHA-256 repositories (SC-040-29)
SAFE_PATH = re.compile(r"(items|sightings|checks|uses|laundry|scans|events|searches|loans)/[A-Za-z0-9._/-]+"
                       r"|(categories|locations|outfits|lists|routines)\.yaml")

# The kind of a commit, from its subject's verb (older commits have no Kind trailer).
KIND_BY_VERB = {
    "seen": "move", "placed": "move", "seen (photo)": "move", "detected": "move", "moved": "move",
    "packed": "move", "unpacked": "move", "packed into": "move", "took out of": "move",
    "checked": "check", "event": "event", "used": "use", "undo use": "use",
    "wore": "wear", "washed": "laundry", "item": "catalogue", "category": "catalogue",
    "outfit": "catalogue", "list": "catalogue", "routine": "catalogue", "place": "plan", "plan": "plan",
    "scan": "scan", "world": "system",
    # Lost mode (spec 033): a find is a sighting, giving up keeps the places you ruled out.
    "found": "move", "searched": "check",
    # Homes and loans (spec 034): a loan, a return and putting things back are sightings too.
    "put back": "move", "lent": "move", "borrowed": "move", "returned": "move", "gave back": "move",
    # Undo (spec 028): an undo commit has the kind of the change it takes back.
    "undo seen": "move", "undo placed": "move", "undo seen (photo)": "move", "undo detected": "move",
    "undo moved": "move", "undo packed": "move", "undo unpacked": "move",
    "undo packed into": "move", "undo took out of": "move",
    "undo checked": "check", "undo event": "event",
    "undo used": "use", "undo wore": "wear", "undo washed": "laundry", "undo found": "move", "undo searched": "check",
    "undo put back": "move", "undo lent": "move", "undo borrowed": "move", "undo returned": "move",
    "undo gave back": "move",
    "undo item": "catalogue",          # spec 035: undoing an add (its things archived)
    "undo place": "plan",              # spec 041: undoing places that were added (ADR-0022)
}
# The append-only logs. An undo (spec 028) appends a retraction next to each record a commit added.
LOG_DIRS = ("sightings", "checks", "uses", "laundry", "events", "searches", "loans")
# The op ids of saves that came with one (spec 060): never undone, and never shown as part of a change.
OPS_DIR = "ops"
SAFE_OP = re.compile(r"[A-Za-z0-9_-]{16,64}")
UNDOABLE_KINDS = ("move", "check", "event", "use", "wear", "laundry")
KINDS = ("move", "event", "use", "wear", "laundry", "check", "catalogue", "plan", "scan", "system")
TRAILER = re.compile(r"^([A-Z][A-Za-z-]*): (.+)$")
# Who asked for a change, when it wasn't you at the dashboard (spec 046, 052): journal, mcp, or agent.
SAFE_VIA = re.compile(r"(?:journal [0-9a-f]{12}|(?:mcp|agent) [a-z0-9_-]{1,24}(?: [0-9a-f]{8,12})?)")
# Multi-person household attribution (spec 013): `By: <name>` trailer.
SAFE_BY = re.compile(r"[\w .@+'’()-]{1,64}")


def commit_verb(subject: str) -> str:
    """"seen" for "seen: Wallet @ Bag", "moved" for "moved 3 items → Bag", "undo seen" for an undo."""
    if ":" in subject:
        return subject.split(":", 1)[0].strip()
    first = subject.split(" ", 1)[0]
    return first


def commit_kind(subject: str) -> str:
    verb = commit_verb(subject)
    if verb in KIND_BY_VERB:
        return KIND_BY_VERB[verb]
    if verb.startswith("undo "):                       # an undo has the kind of what it took back
        return KIND_BY_VERB.get(verb[5:], "system")
    return "system"


def size_of(path: Path) -> int:
    """0 for a file that went away meanwhile: packing goes on beside saves."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def split_message(raw: str) -> tuple[str, str, dict[str, str]]:
    """(subject, body, trailers) from a full commit message."""
    paras = raw.strip("\n").split("\n\n")
    subject = paras[0].strip()
    trailers: dict[str, str] = {}
    rest = paras[1:]
    if rest:
        lines = [l for l in rest[-1].splitlines() if l.strip()]
        if lines and all(TRAILER.match(l) for l in lines):
            trailers = {m.group(1): m.group(2) for m in map(TRAILER.match, lines)}
            rest = rest[:-1]
    return subject, "\n\n".join(rest).strip(), trailers


class WorldWriteError(RuntimeError):
    """Raised when a change can't be committed. The working tree has been restored."""


@dataclass
class Op:
    """The id a caller gave its change, so that sending it twice saves it once (spec 060). `what` is a hash of the request."""
    id: str
    what: str
    commit: str | None = None       # the commit it was saved with, once there is one
    items: list[str] = field(default_factory=list)      # the things it was about, a new one's id too: a squash can't lose them


class WorldBusyError(WorldWriteError):
    """Another save, usually another program's, held the lock for too long. This one changed nothing."""

    def __init__(self) -> None:
        super().__init__("lastseen is still busy with another save. Nothing was changed: try again in a moment.")


def _grab(path: Path, deadline: float):
    """The operating system's lock on a small file, as the open file that holds it."""
    fh = os.fdopen(os.open(str(path), os.O_CREAT | os.O_RDWR), "r+b", buffering=0)
    try:
        while True:
            try:
                fh.seek(0)
                if msvcrt is not None:
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in _TAKEN:
                    raise WorldWriteError(f"{path.parent} can't be locked, so nothing can be saved there: {exc}") from exc
                if time.monotonic() >= deadline:
                    raise WorldBusyError() from None
                time.sleep(0.01)
        if not os.fstat(fh.fileno()).st_size:
            fh.write(b"\0")                 # Windows locks a byte, so let there be one
        return fh
    except BaseException:
        fh.close()
        raise


@contextmanager
def starting(data_dir: Path) -> Iterator[None]:
    """One program at a time sets up or opens a data folder. The shared lock can't do this: it lives in `.git`, which may not
    be there yet, and SQLite's tables are made before it's opened."""
    lock = _grab(Path(data_dir) / ".starting.lock", time.monotonic() + _FILE_LOCK_TIMEOUT_S)
    try:
        yield
    finally:
        _let_go(lock)


def _let_go(fh) -> None:
    try:
        if msvcrt is not None:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        fh.close()


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):  # never emit &anchors / *aliases: diffs must stay literal
        return True


def dump_yaml(data) -> str:
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True,
                     default_flow_style=False, width=100)


@dataclass
class Transaction:
    repo: "WorldRepo"
    message: str
    when: datetime | None
    _originals: dict[str, bytes | None] = field(default_factory=dict)
    sha: str | None = None
    body: list[str] = field(default_factory=list)      # one line per object, "- Wallet: Bag → Car"
    event: str | None = None
    undoes: str | None = None                           # the commit an undo takes back (spec 028)
    via: str | None = None                              # who asked for it (spec 046: "journal <hash>")
    by: str | None = None                               # household member who logged it (spec 013: "By: <name>")
    _items: set[str] = field(default_factory=set)
    _records: list[dict] = field(default_factory=list)  # every JSONL record appended: their facts become trailers (049)

    def _remember(self, rel: str) -> Path:
        path = self.repo.root / rel
        if ".." in Path(rel).parts or Path(rel).is_absolute():          # an id out of someone's backup (spec 065)
            raise WorldWriteError(f"not a file of this home: {rel}")
        if not self._originals:
            self.repo._mark_saving()
        if rel not in self._originals:
            self._originals[rel] = path.read_bytes() if path.exists() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def write_yaml(self, rel: str, data) -> None:
        if rel.startswith("items/"):
            self._items.add(rel[len("items/"):-len(".yaml")])
        self._remember(rel).write_text(dump_yaml(data), encoding="utf-8", newline="\n")

    def write_text(self, rel: str, text: str) -> None:
        self._remember(rel).write_text(text, encoding="utf-8", newline="\n")

    def append_jsonl(self, rel: str, records: list[dict]) -> None:
        path = self._remember(rel)
        for rec in records:
            self._items.update(_record_items(rec))
        self._records.extend(records)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            for rec in records:
                fh.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")

    def changes_something(self) -> bool:
        """Do the files differ from what they were? Then git will make a commit."""
        return any((path.read_bytes() if (path := self.repo.root / rel).exists() else None) != original
                   for rel, original in self._originals.items())

    def note_op(self, op: Op) -> None:
        """Written next to the change, in the same commit, so one can't be there without the other."""
        at, op.items = now(), sorted(self._items)
        path = self._remember(f"{OPS_DIR}/{at.astimezone():%Y/%m/%d}.jsonl")
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"id": op.id, "saved_at": iso(at), "what": op.what, "items": op.items}) + "\n")

    def touched(self) -> list[str]:
        return list(self._originals)

    def full_message(self) -> str:
        """Subject, an optional body (one line per object), then the trailers."""
        parts = [self.message.strip()]
        if self.body:
            parts.append("\n".join(self.body))
        trailers = [f"Kind: {commit_kind(self.message)}"]
        if self.event:
            trailers.append(f"Event: {self.event}")
        if self.undoes:
            trailers.append(f"Undoes: {self.undoes}")
        if self.via:
            trailers.append(f"Via: {self.via}")
        if self.by:
            trailers.append(f"By: {self.by}")
        if self._items:
            trailers.append(f"Items: {', '.join(sorted(self._items))}")
        # spec 049: what `git log` alone needs to mine the history: where things went, when it happened (not when it
        # was committed: a journal line or a backdated seed is committed later), and which routine or outing it was.
        facts = record_facts(self._records)
        if facts["places"]:
            trailers.append(f"Places: {', '.join(facts['places'])}")
        if facts["when"]:
            trailers.append(f"When: {facts['when']}")
        if facts["routine"]:
            trailers.append(f"Routine: {facts['routine']}")
        if facts["returns"]:
            trailers.append(f"Returns: {facts['returns']}")
        parts.append("\n".join(trailers))
        return "\n\n".join(parts) + "\n"

    def rollback(self) -> None:
        for rel, original in self._originals.items():
            path = self.repo.root / rel
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(original)


class WorldRepo:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._lock = threading.RLock()
        self.on_commit = None        # called with each new commit's sha and its parent's (World indexes it, spec 020)
        self.in_gate = None          # says whether this thread is inside World's save gate (spec 055); None: no World here
        self._via = threading.local()  # set by `via()`: this thread's commits carry a `Via:` trailer (spec 046)
        self._by: ContextVar[str | None] = ContextVar("lastseen_by", default=None)
        self._op: ContextVar[Op | None] = ContextVar("lastseen_op", default=None)
        self._head_cache: str | None = None

    # ── plumbing ────────────────────────────────────────────────────────────
    def git(self, *args: str, env: dict | None = None, input_text: str | None = None,
            check: bool = True) -> str:
        proc = procs.run(
            ["git", *GIT_IDENTITY, *args], cwd=self.root, text=True,
            encoding="utf-8", errors="replace",
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}, input=input_text,
            pass_fds=self._lock_fds(),
        )
        if check and proc.returncode != 0:
            raise subprocess.CalledProcessError(proc.returncode, args, proc.stdout, proc.stderr)
        return proc.stdout

    def _lock_fds(self) -> tuple[int, ...]:
        """The shared lock, for git to hold too: if this program is killed while git runs, the next save waits until git
        is done. Windows has no such thing; there `_clear_git_locks` waits instead."""
        if fcntl is None:
            return ()
        return tuple(fh.fileno() for fh, _ in getattr(_THREAD_FILE_LOCKS, "held", {}).values())

    def _git_dir(self) -> Path | None:
        dot_git = self.root / ".git"
        if dot_git.is_dir():
            return dot_git
        if dot_git.is_file():
            try:
                raw = dot_git.read_text(encoding="utf-8").strip()
                if raw.startswith("gitdir:"):
                    target = Path(raw[7:].strip())
                    return target if target.is_absolute() else (self.root / target).resolve()
            except OSError:
                return None
        return None

    @contextmanager
    def file_lock(self, wait_s: float | None = None) -> Iterator[None]:
        """Re-entrant in-process + cross-process OS lock on `<gitdir>/lastseen.lock`. The operating system lets go of it
        when a program ends, however it ends. Waits `wait_s` (`_FILE_LOCK_TIMEOUT_S`) at most, then raises `WorldBusyError`."""
        with self._lock:
            git_dir = self._git_dir()
            if git_dir is None:
                yield
                return
            lock_path = git_dir / "lastseen.lock"
            key = os.path.normcase(os.path.abspath(str(lock_path)))
            held: dict[str, list] = getattr(_THREAD_FILE_LOCKS, "held", None)
            if held is None:
                held = {}
                _THREAD_FILE_LOCKS.held = held
            if key in held:
                held[key][1] += 1
                try:
                    yield
                finally:
                    held[key][1] -= 1
                return
            deadline = time.monotonic() + (_FILE_LOCK_TIMEOUT_S if wait_s is None else wait_s)
            # Whoever waits for the lock holds the turn, so a program that saves many times in a row (a long journal)
            # has to let the others in between: it can't take its own next turn first.
            turn = _grab(git_dir / "lastseen.turn", deadline)
            try:
                fh = _grab(lock_path, deadline)
            finally:
                _let_go(turn)
            held[key] = [fh, 1]
            try:
                yield
            finally:
                held.pop(key, None)
                _let_go(fh)

    def exists(self) -> bool:
        return (self.root / ".git").exists()

    def init(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.exists():
            self.git("init", "-q", "-b", "main")
            self._head_cache = None

    def head(self) -> str | None:
        out = self.git("rev-parse", "--verify", "-q", "HEAD", check=False).strip()
        self._head_cache = out or None
        return self._head_cache

    def _read_packed_ref(self, git_dir: Path, ref: str) -> str | None:
        packed = git_dir / "packed-refs"
        if not packed.is_file():
            return None
        try:
            for line in packed.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or line.startswith("^"):
                    continue
                parts = line.split(None, 1)
                if len(parts) == 2 and parts[1] == ref and SAFE_REV.fullmatch(parts[0]):
                    return parts[0]
        except OSError:
            return None
        return None

    def fast_head(self) -> str | None:
        """Read HEAD straight from `.git/` without spawning git when loose or packed refs are present."""
        git_dir = self._git_dir()
        if git_dir is None:
            return self.head()
        head_file = git_dir / "HEAD"
        try:
            raw = head_file.read_text(encoding="utf-8").strip()
        except OSError:
            return self.head()
        if raw.startswith("ref: "):
            ref = raw[5:].strip()
            if not ref or ref.startswith("/") or ".." in ref.split("/"):
                return self.head()
            ref_file = git_dir / ref
            if ref_file.is_file():
                try:
                    sha = ref_file.read_text(encoding="utf-8").strip()
                    if SAFE_REV.fullmatch(sha):
                        self._head_cache = sha
                        return sha
                except OSError:
                    pass
            packed = self._read_packed_ref(git_dir, ref)
            if packed:
                self._head_cache = packed
                return packed
            # Unborn branch or non-standard ref storage: fall back to git.
            return self.head()
        if SAFE_REV.fullmatch(raw):
            self._head_cache = raw
            return raw
        return self.head()

    def is_ancestor(self, old: str, new: str) -> bool:
        """Return True if commit `old` is an ancestor of (or equal to) `new` in git."""
        if not (old and new and SAFE_REV.fullmatch(old) and SAFE_REV.fullmatch(new)):
            return False
        proc = subprocess.run(
            ["git", *GIT_IDENTITY, "merge-base", "--is-ancestor", old, new],
            cwd=self.root, capture_output=True, text=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        return proc.returncode == 0

    # ── writing ─────────────────────────────────────────────────────────────
    @contextmanager
    def via(self, name: str) -> Iterator[None]:
        """Every commit this thread makes inside the block says who asked for it (`Via: journal 3f2a…`, spec 046)."""
        if not SAFE_VIA.fullmatch(name):
            raise ValueError(f"not a Via value: {name!r}")
        before = getattr(self._via, "name", None)
        self._via.name = name
        try:
            yield
        finally:
            self._via.name = before

    @contextmanager
    def by(self, actor: str) -> Iterator[None]:
        """Every commit in this execution context records `By: <actor>` (spec 013)."""
        clean = " ".join(str(actor or "").split())
        if not SAFE_BY.fullmatch(clean):
            raise ValueError(f"not a By value: {actor!r}")
        token = self._by.set(clean)
        try:
            yield
        finally:
            self._by.reset(token)

    @property
    def op(self) -> Op | None:
        return self._op.get()

    @contextmanager
    def as_op(self, op: Op) -> Iterator[Op]:
        """What is saved inside the block is saved once, however often it's sent (spec 060). The first commit carries the id,
        so a change that can be sent again has to be one commit."""
        token = self._op.set(op)
        try:
            yield op
        finally:
            self._op.reset(token)

    @contextmanager
    def transaction(self, message: str, when: datetime | None = None) -> Iterator[Transaction]:
        """Write files inside the block; they're committed together when it exits. A `World`'s repo refuses one outside
        its save gate (spec 055): what the caller read could be out of date by now."""
        if self.in_gate and not self.in_gate():
            raise RuntimeError("A save has to go through World.saving(): mark the method @saves (spec 055).")
        with self.file_lock():
            tx = Transaction(
                self, message, when,
                via=getattr(self._via, "name", None),
                by=self._by.get(),
            )
            committed = False
            try:
                yield tx
                op = self.op
                if op and not op.commit and tx.changes_something():
                    tx.note_op(op)
                paths = tx.touched()
                if not paths:
                    return
                env = {}
                if when is not None:
                    stamp = when.isoformat()
                    env = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
                self.git("add", "--", *paths)
                before = self.fast_head()
                try:
                    self.git("commit", "-q", "--no-verify", "--cleanup=verbatim", "-F", "-", "--", *paths,
                             env=env, input_text=tx.full_message())
                except subprocess.CalledProcessError as exc:
                    if "nothing to commit" in (exc.stdout or "") + (exc.stderr or ""):
                        self._drop_mark()
                        return  # the files already said this: no new version
                    if self.fast_head() == before:
                        raise
                    self.git("reset", "-q", check=False)    # it landed, and git failed on its index afterwards
                committed = True
                tx.sha, *parents = self.git("rev-parse", "HEAD", "HEAD^@").split()
                self._drop_mark()
                self._head_cache = tx.sha
                if op and not op.commit:
                    op.commit = tx.sha
            except Exception as exc:
                tx.sha = None
                if not committed:                   # what's in git stays: putting the old files back would undo it
                    tx.rollback()
                    self.git("reset", "-q", check=False)
                    if self._clean(tx.touched()):
                        self._drop_mark()           # all put back, so there's nothing for the next save to set aside
                self._head_cache = None
                if isinstance(exc, subprocess.CalledProcessError):
                    raise WorldWriteError(exc.stderr.strip() or str(exc)) from exc
                raise
            if tx.sha and self.on_commit:
                self.on_commit(tx.sha, parents[0] if parents else None)

    # ── crash recovery (spec 040, B-06; while other programs run, spec 055) ─
    def _saving_mark(self) -> Path:
        """A file that is there from a save's first write until its commit, or until what it wrote was put back. Found with
        the lock held, it means a save was cut off."""
        return (self._git_dir() or self.root / ".git") / "lastseen.saving"

    def _mark_saving(self) -> None:
        self._saving_mark().write_text("A lastseen save is under way, or was cut off.\n", encoding="utf-8")

    @contextmanager
    def _marked(self) -> Iterator[None]:
        """git moves refs in here. If the power goes, the next save finds the mark and clears the lock files git left."""
        self._mark_saving()
        try:
            yield
        finally:
            self._drop_mark()

    def _clean(self, paths: list[str]) -> bool:
        try:
            return not self.git("status", "--porcelain", "--", *paths).strip()
        except (OSError, subprocess.CalledProcessError):
            return False

    def _drop_mark(self) -> None:
        """Never fails a save: on Windows a virus scanner can hold the file for a moment. Left behind, it costs the next
        save one `git status`."""
        try:
            self._saving_mark().unlink(missing_ok=True)
        except OSError:
            pass

    def interrupted(self) -> bool:
        return self._saving_mark().exists()

    def _clear_git_locks(self) -> None:
        """git killed in the middle leaves its own lock files, and every later commit fails on them. Only the ones made
        since the cut-off save began are cleared, and only after a git that outlived its program had time to finish."""
        git_dir, mark = self._git_dir(), self._saving_mark()
        if git_dir is None or not mark.exists():
            return
        since = mark.stat().st_mtime_ns
        locks = [git_dir / "index.lock", git_dir / "HEAD.lock", git_dir / "packed-refs.lock", *(git_dir / "refs" / "heads").rglob("*.lock")]
        deadline = time.monotonic() + _GIT_FINISH_S
        for lock in locks:
            try:
                while lock.stat().st_mtime_ns >= since and time.monotonic() < deadline:
                    time.sleep(0.05)
                if lock.stat().st_mtime_ns >= since:
                    lock.unlink()
            except FileNotFoundError:
                pass

    WORLD_PATHS = ("items", "sightings", "checks", "uses", "laundry", "events", "searches", "loans", "scans", OPS_DIR, "categories.yaml",
                   "locations.yaml", "outfits.yaml", "lists.yaml", "routines.yaml", "README.md")

    def dirty_paths(self) -> list[str]:
        """World files that differ from HEAD: modified, deleted, staged or untracked."""
        out = self.git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *self.WORLD_PATHS,
                       check=False)
        entries, paths = out.split("\0"), []
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            if len(entry) < 4:
                continue
            paths.append(entry[3:])
            if entry[0] in "RC":            # a rename or copy is followed by its original path
                i += 1
        return paths

    def recover_dirty(self, dest: Path) -> list[str]:
        """Copy every uncommitted world file to `dest` (outside the repo), then reset the tree to HEAD. Called on start
        and before a save that finds `interrupted()`, so a write that crashed before its commit can't be adopted by the
        next one. Refuses to go on (`WorldWriteError`) when the tree can't be reset: the next save would adopt it.
        Returns the paths that were set aside."""
        with self.file_lock():
            self._clear_git_locks()
            if self.head() is None:
                return []
            paths = self.dirty_paths()
            if not paths:
                self._drop_mark()
                return []
            for rel in paths:
                src = self.root / rel
                if src.is_file():
                    target = dest / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, target)
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "README.txt").write_text(
                "lastseen stopped in the middle of saving, so these files were left uncommitted in the\n"
                "world repo. They were copied here and the world repo was reset to its last commit.\n"
                "Nothing here is in git. Paths are relative to data/world.\n\n" + "\n".join(paths) + "\n",
                encoding="utf-8")
            # Reset only what was copied: a tracked file outside WORLD_PATHS that the owner edits by
            # hand keeps its uncommitted change. `git checkout HEAD -- .` would discard it uncopied.
            self.git("reset", "-q", "--", *paths, check=False)
            in_head = [p for p in self.git("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *paths,
                                           check=False).split("\0") if p]
            if in_head:
                self.git("checkout", "HEAD", "--", *in_head, check=False)
            self.git("clean", "-fdq", "--", *self.WORLD_PATHS, check=False)
            self._head_cache = None
            if self.dirty_paths():
                raise WorldWriteError(f"A save was cut off, and git couldn't take it back. A copy is in {dest}.")
            self._drop_mark()
            return paths

    # ── space-efficient storage & compaction (spec 050, ADR-0020) ───────────
    def storage_stats(self) -> dict:
        """Git object counts, packfile vs loose bytes, working-tree bytes, and commit-graph status."""
        out = self.git("count-objects", "-v", check=False)
        parsed: dict[str, int] = {}
        for line in out.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                try:
                    parsed[k.strip()] = int(v.strip())
                except ValueError:
                    pass
        git_dir = self.root / ".git"
        git_bytes = sum(size_of(p) for p in git_dir.rglob("*") if p.is_file()) if git_dir.exists() else 0
        working_bytes = 0
        if self.root.exists():
            for rel in self.WORLD_PATHS:
                p = self.root / rel
                if p.is_file():
                    working_bytes += size_of(p)
                elif p.is_dir():
                    working_bytes += sum(size_of(f) for f in p.rglob("*") if f.is_file())
        loose_objects = parsed.get("count", 0)
        packed_objects = parsed.get("in-pack", 0)
        return {
            "loose_objects": loose_objects,
            "loose_bytes": parsed.get("size", 0) * 1024,
            "packed_objects": packed_objects,
            "total_objects": loose_objects + packed_objects,
            "packs": parsed.get("packs", 0),
            "pack_bytes": parsed.get("size-pack", 0) * 1024,
            "git_bytes": git_bytes,
            "working_bytes": working_bytes,
            "commit_graph": (git_dir / "objects" / "info" / "commit-graph").exists(),
        }

    def compact(self) -> dict:
        """Losslessly delta-pack loose objects and build a changed-paths commit-graph (ADR-0020). Saves go on meanwhile
        (ADR-0029): git allows it, because `-A` keeps every object that nothing refers to yet, so one that a save is about to
        use can't disappear. Only moving the branch into the packed refs takes the shared lock, for a moment."""
        before = self.storage_stats()
        head = self.head()
        if head:
            with self.file_lock(), self._marked():
                self.git("pack-refs", "--all", check=False)
            self.git("repack", "-A", "-d", "-q", "--depth=50", "--window=50")
            self.git("commit-graph", "write", "--reachable", "--changed-paths", check=False)
        after = self.storage_stats()
        return {"head": head, "before": before, "after": after,
                "saved_bytes": max(0, before["git_bytes"] - after["git_bytes"])}

    def archive_history(self, bundle_out: Path, squash: bool = False, gate=None) -> dict:
        """Write a lossless git bundle of the full history, and optionally replace the history with one snapshot commit of
        the same files (preserving `World.rebuild()`). The branch moves from the old history to the new one in a single
        step, so a program that dies here leaves one or the other. Only squashing keeps others from saving: `gate` is
        `World`'s (the shared lock without one)."""
        head_before = self.head()
        if not head_before:
            raise WorldWriteError("World repo has no commits yet.")
        before = self.storage_stats()
        bundle_out = Path(bundle_out).expanduser()
        if bundle_out.resolve().is_relative_to(self.root.resolve()):
            raise WorldWriteError("Write the archive bundle outside data/world.")
        bundle_out.parent.mkdir(parents=True, exist_ok=True)
        self.bundle(bundle_out)
        freed = True
        if squash:
            with (gate or self.file_lock)():
                if self.head() != head_before:          # something was saved meanwhile, and it has to be in the bundle too
                    head_before = self.head()
                    self.bundle(bundle_out)
                freed = self._squash(head_before)
        with procs.time_limit(120):                     # it's done: say so, even when the time for it was used up
            after = self.storage_stats()
        return {
            "bundle": str(bundle_out.resolve()),
            "bundle_bytes": bundle_out.stat().st_size,
            "squashed": squash,
            "space_freed": freed,
            "head_before": head_before,
            "head_after": self.fast_head(),
            "before": before,
            "after": after,
            "saved_bytes": max(0, before["git_bytes"] - after["git_bytes"]),
        }

    def _squash(self, head: str) -> bool:
        """The history becomes one commit. False: that worked, but the time was over before the old objects were gone."""
        msg = (
            f"world: snapshot archive (from {head[:12]})\n\n"
            f"Kind: system\n"
            f"Archived-From: {head}\n"
        )
        snapshot = self.git("commit-tree", f"{head}^{{tree}}", "-F", "-", input_text=msg).strip()
        with self._marked():
            self.git("update-ref", "-m", "lastseen: squash", "HEAD", snapshot, head)
            self._head_cache = None
            try:
                # The rest only gives the space back, and nothing may save while unused objects go. What git remembers of
                # the backup remote holds the old history too.
                for ref in self.git("for-each-ref", "--format=%(refname)", "refs/remotes", check=False).split():
                    self.git("update-ref", "-d", ref, check=False)
                self.git("reflog", "expire", "--expire=now", "--all", check=False)
                self.git("repack", "-a", "-d", "-q", "--depth=50", "--window=50", check=False)
                self.git("prune", "--expire=now", check=False)
                self.git("commit-graph", "write", "--reachable", "--changed-paths", check=False)
            except (procs.TookTooLong, procs.Stopped):
                return False
        return True

    # ── reading the working tree ────────────────────────────────────────────
    def read_yaml(self, rel: str, default=None):
        path = self.root / rel
        if not path.exists():
            return default
        return yaml.safe_load(path.read_text(encoding="utf-8"))

    def read_jsonl_dir(self, rel_dir: str) -> list[dict]:
        base = self.root / rel_dir
        if not base.exists():
            return []
        out = []
        for path in sorted(base.rglob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    out.append(json.loads(line))
        return out

    def item_files(self) -> list[Path]:
        return sorted((self.root / "items").glob("*.yaml"))

    # ── reading history ─────────────────────────────────────────────────────
    def log_file(self, rel: str) -> list[dict]:
        """Commits that touched one file, newest first."""
        out = self.git("log", "--format=%H%x1f%cI%x1f%s", "--", rel, check=False)
        rows = []
        for line in out.splitlines():
            sha, when, subject = line.split("\x1f", 2)
            rows.append({"commit": sha, "committed_at": when, "message": subject})
        return rows

    def cat_many(self, specs: list[str]) -> list[tuple[str | None, str | None]]:
        """Resolve many '<rev>:<path>' specs in one `git cat-file --batch` call.

        Returns (object sha, content) per spec, or (None, None) if the spec doesn't exist.
        """
        if not specs:
            return []
        proc = subprocess.run(["git", "cat-file", "--batch"], cwd=self.root, capture_output=True,
                              input=("\n".join(specs) + "\n").encode("utf-8"))
        data, pos, out = proc.stdout, 0, []
        for _ in specs:
            nl = data.index(b"\n", pos)
            header = data[pos:nl].decode("utf-8").split()
            pos = nl + 1
            if len(header) < 3 or header[-1] == "missing":
                out.append((None, None))
                continue
            size = int(header[2])
            out.append((header[0], data[pos:pos + size].decode("utf-8")))
            pos += size + 1
        return out

    def rev_parse_many(self, specs: list[str]) -> list[str | None]:
        return [sha for sha, _ in self.cat_many(specs)]

    def diff(self, commit: str, rel: str) -> str | None:
        if not SAFE_REV.fullmatch(commit) or not SAFE_PATH.fullmatch(rel) or ".." in rel:
            return None
        exists = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=self.root,
                                capture_output=True).returncode == 0
        if not exists:
            return None
        proc = subprocess.run(["git", *GIT_IDENTITY, "show", "--format=", "--no-color", commit, "--", rel],
                              cwd=self.root, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.stdout if proc.returncode == 0 else None

    def history(self, limit: int = 50) -> list[dict]:
        out = self.git("log", f"-n{limit}", "--format=%x1e%H%x1f%cI%x1f%s", "--name-only",
                       check=False)
        rows = []
        for chunk in out.split("\x1e"):
            if not chunk.strip():
                continue
            head, *files = chunk.strip("\n").split("\n")
            sha, when, subject = head.split("\x1f", 2)
            rows.append({"commit": sha, "short": sha[:7], "committed_at": when,
                         "message": subject, "files": [f for f in files if f and not f.startswith(OPS_DIR + "/")]})
        return rows

    def describe(self, rev: str | None = None) -> list[dict]:
        """The commit index (spec 020): one row per commit, oldest first, or just `rev`. Kind, body
        and event come from the message; the items and places a commit touched come from its
        files (items/<id>.yaml) and the records it appended to the JSONL logs."""
        fmt = "--format=%x1e%H%x1f%cI%x1f%B%x1d"
        args = ["log", "--reverse", "--root", "-p", "--unified=0", "--no-color", "--no-renames", fmt]
        if rev is not None:
            if not SAFE_REV.fullmatch(rev):
                return []
            args = ["show", "-p", "--unified=0", "--no-color", "--no-renames", fmt, rev]
        out = self.git(*args, check=False)
        rows = []
        for chunk in out.split("\x1e"):
            if not chunk.strip():
                continue
            head, _, patch = chunk.partition("\x1d")
            sha, at, raw = head.split("\x1f", 2)
            subject, body, trailers = split_message(raw)
            files, items, places, current, records = [], set(), set(), "", []
            for line in patch.splitlines():
                if line.startswith("diff --git a/"):
                    current = line.split(" b/", 1)[1]
                    if current.startswith(OPS_DIR + "/"):
                        continue
                    files.append(current)
                    if current.startswith("items/") and current.endswith(".yaml"):
                        items.add(current[len("items/"):-len(".yaml")])
                elif line.startswith("+{") and current.endswith(".jsonl"):
                    try:
                        rec = json.loads(line[1:])
                    except ValueError:
                        continue
                    items.update(_record_items(rec))
                    places.update(_record_places(rec))
                    records.append(rec)
            kind = trailers.get("Kind") or commit_kind(subject)
            undoes = trailers.get("Undoes")
            via = trailers.get("Via")
            by = trailers.get("By")
            facts = record_facts(records)
            rows.append({"sha": sha, "at": at, "kind": kind if kind in KINDS else "system",
                         "subject": subject, "body": body, "event": trailers.get("Event"),
                         "undoes": undoes if undoes and SAFE_REV.fullmatch(undoes) else None,
                         "via": via if via and SAFE_VIA.fullmatch(via) else None,
                         "by": by if by and SAFE_BY.fullmatch(by) else None,
                         # spec 049: when it happened (the records' earliest time, else the commit's), its routine,
                         # the outing a way back returns, and each sighting's move
                         "happened_at": facts["when"] or at, "routine": facts["routine"],
                         "returns": facts["returns"], "moves": facts["moves"],
                         "items": sorted(items), "places": sorted(places), "files": files})
        return rows

    def added_records(self, rev: str) -> list[tuple[str, dict]]:
        """(path, record) for every line a commit appended to a JSONL log, in order (spec 028)."""
        if not SAFE_REV.fullmatch(rev or ""):
            return []
        out = self.git("show", "-p", "--unified=0", "--no-color", "--no-renames", "--format=", rev, "--",
                       *LOG_DIRS, check=False)
        found, current = [], ""
        for line in out.splitlines():
            if line.startswith("diff --git a/"):
                current = line.split(" b/", 1)[1]
            elif line.startswith("+{") and current.endswith(".jsonl"):
                try:
                    found.append((current, json.loads(line[1:])))
                except ValueError:
                    continue
        return found

    def added_and_changed(self, rev: str, rel_dir: str = "items") -> tuple[list[str], list[str]]:
        """(ids added, ids changed) by one commit under `rel_dir`, from the file names (spec 035: undoing an add
        archives what it created). `--root`: the first commit adds everything."""
        if not SAFE_REV.fullmatch(rev or "") or not re.fullmatch(r"[a-z]+", rel_dir):
            return [], []
        out = self.git("diff-tree", "--root", "--no-commit-id", "-r", "--no-renames", "--name-status", rev, "--",
                       rel_dir, check=False)
        added, changed = [], []
        for line in out.splitlines():
            status, _, path = line.partition("\t")
            if not path.endswith(".yaml"):
                continue
            key = path[len(rel_dir) + 1:-len(".yaml")]
            (added if status == "A" else changed if status == "M" else []).append(key)
        return added, changed

    def bundle(self, dest: Path) -> None:
        """`git bundle create <dest> --all`: every ref and the whole history in one file (spec 035, ADR-0016). `dest`
        is a path lastseen chose, never request input."""
        self.git("bundle", "create", str(Path(dest).resolve()), "--all")

    def tree_files(self, rev: str, rel_dir: str) -> list[str]:
        if not SAFE_REV.fullmatch(rev):
            return []
        out = self.git("ls-tree", "-r", "--name-only", rev, "--", rel_dir, check=False)
        return [l for l in out.splitlines() if l]

    def parent(self, rev: str) -> str | None:
        if not SAFE_REV.fullmatch(rev):
            return None
        out = self.git("rev-parse", "--verify", "-q", f"{rev}^", check=False).strip()
        return out or None

    def latest_commit_per_file(self, rel_dir: str) -> dict[str, str]:
        """{path: newest commit touching it} for every file under a directory, in one git call."""
        out = self.git("log", "--format=%x1e%H", "--name-only", "--", rel_dir, check=False)
        latest: dict[str, str] = {}
        for chunk in out.split("\x1e"):
            lines = [l for l in chunk.strip("\n").split("\n") if l]
            if not lines:
                continue
            sha, files = lines[0], lines[1:]
            for f in files:
                latest.setdefault(f, sha)
        return latest

    def record_commits(self, *rel_dirs: str) -> dict[str, str]:
        """{record id: commit that added it} for JSONL logs, from one pass over the patches."""
        out = self.git("log", "--reverse", "--root", "--format=%x1e%H", "-p", "--unified=0", "--no-color",
                       "--", *rel_dirs, check=False)
        found: dict[str, str] = {}
        for chunk in out.split("\x1e"):
            if not chunk.strip():
                continue
            sha, _, patch = chunk.partition("\n")
            for line in patch.splitlines():
                if line.startswith("+{"):
                    try:
                        found[json.loads(line[1:])["id"]] = sha.strip()
                    except (ValueError, KeyError):
                        continue
        return found


RECORD_TIMES = ("seen_at", "at", "checked_at", "used_at", "washed_at", "ended_at")
SAFE_ID = re.compile(r"[A-Za-z0-9._:-]{1,80}")


def record_facts(records: list[dict]) -> dict:
    """What a commit's appended records say, for its trailers and the commit index (spec 049): the places they name,
    when the earliest of them happened, the routine and the way back an event record names, and each sighting's move
    (item → place). Retractions (an undo) say nothing of their own."""
    places: set[str] = set()
    times: list[tuple[datetime, str]] = []
    moves: list[dict] = []
    routine = returns = None
    for rec in records:
        if not isinstance(rec, dict) or "retracts" in rec or "closes" in rec:
            continue
        places |= _record_places(rec)
        for key in RECORD_TIMES:
            value = rec.get(key)
            if isinstance(value, str):
                try:
                    times.append((datetime.fromisoformat(value), value))
                except ValueError:
                    pass
                break
        if isinstance(rec.get("moves"), list):                     # an event record (spec 021)
            if isinstance(rec.get("routine"), str) and SAFE_ID.fullmatch(rec["routine"]):
                routine = routine or rec["routine"]
            if isinstance(rec.get("returns"), str) and SAFE_ID.fullmatch(rec["returns"]):
                returns = returns or rec["returns"]
        elif isinstance(rec.get("seen_at"), str) and isinstance(rec.get("item"), str) and isinstance(rec.get("location"), str):
            moves.append({"item": rec["item"], "to": rec["location"]})
    when = min(times, key=lambda t: t[0])[1] if times else None
    return {"places": sorted(p for p in places if SAFE_ID.fullmatch(p)), "when": when, "routine": routine,
            "returns": returns, "moves": moves}


def _record_items(rec: dict) -> set[str]:
    out = set()
    if isinstance(rec.get("item"), str):
        out.add(rec["item"])
    for move in rec.get("moves") or []:
        if isinstance(move, dict) and isinstance(move.get("item"), str):
            out.add(move["item"])
    return out


def _record_places(rec: dict) -> set[str]:
    out = set()
    if isinstance(rec.get("location"), str):
        out.add(rec["location"])
    if isinstance(rec.get("person"), str):             # a loan (spec 034): the person is where it went
        out.add(rec["person"])
    for move in rec.get("moves") or []:
        if isinstance(move, dict) and isinstance(move.get("to"), str):
            out.add(move["to"])
    return out
