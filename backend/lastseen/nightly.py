"""The nightly encrypted backup (spec 058, ADR-0030): history, photos and safe settings, in a folder you choose.

    <your folder>/lastseen-<key id>/
      README.txt                         how to restore, in plain words
      vault                              says that this is the folder: an unplugged drive's empty mount doesn't have it
      photos/<2>/<name>                  each photo once; its name says nothing about it
      archives/<name>.0000, …            the older histories that "Bundle & squash" set aside, once each
      backups/<n>-<when>/history.0000, … the whole history, as a git bundle in pieces
      backups/<n>-<when>/manifest        written last: a backup without one was cut off and doesn't count

Backups are in the order of <n>, never of <when>: clocks jump. 

Everything but the README is sealed (`crypt.py`) with the recovery key, which is shown once and kept in
`data/config/backup.json`, so that the computer can back up by itself. Once a week a job restores the newest backup into a
temporary folder and counts.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import reminders
from .backup import BackupError, CouldntFinish, describe_snapshot, put_back, sha256_of, take_snapshot
from .crypt import Keys, WontOpen, new_key
from .errors import DomainError
from .photos import SUFFIXES
from .proc import check_time
from .safefile import patiently, read_text, read_to_change, settings_lock, write_atomic
from .util import iso, now, parse_dt

FORMAT = "lastseen-nightly/1"
STAMP = re.compile(r"\d{4,}-\d{8}T\d{6}")
OURS = re.compile(r"[0-9a-f]{64}")              # a file named by `Keys.name`
PIECE = re.compile(r"\.?history\.\d{4}(\.[0-9a-f]+\.tmp)?|\.?manifest(\.[0-9a-f]+\.tmp)?")
PIECE_BYTES = 64 * 1024 * 1024                  # a big file is sealed in pieces, so it never has to fit in memory
TEST_DAYS, LATE_DAYS, UNTESTED_DAYS, KEY_DAYS = 7, 3, 21, 180
CUT_OFF_S = 24 * 3600                           # what no backup refers to is left alone this long: another computer may be at it
MISSING_PLACE, DAMAGED = "backup_place_missing", "backup_damaged"
SETTINGS = ("enabled", "interval_minutes", "min_priority", "muted_kinds", "snoozed")      # never the webhook: it can hold a secret

README = """This folder holds encrypted backups of lastseen: your things, their history and their photos.

To restore, install lastseen on any computer and run, in its folder:

    uv run --project backend lastseen restore "<this folder>" --into "<a new, empty folder>"

It asks for your recovery key: 9 groups of 4 letters and digits. Without the key nobody can open these files,
and nobody can make a new one for them. Don't change or rename anything in here.
"""


# ── settings ────────────────────────────────────────────────────────────────
def _path(data_dir: Path) -> Path:
    return Path(data_dir) / "config" / "backup.json"


def load(data_dir: Path) -> dict[str, Any]:
    try:
        raw = json.loads(read_text(_path(data_dir)))
    except (OSError, ValueError):
        raw = None
    raw = raw if isinstance(raw, dict) else {}
    ok = isinstance(raw.get("place"), str) and _is_key(raw.get("key"))
    return {"on": ok and bool(raw.get("on")), "broken": not ok and _path(data_dir).exists(),
            **{k: raw.get(k) if ok else None for k in ("place", "key", "made_at", "since", "key_checked_at")}}


def _is_key(text: Any) -> bool:
    try:
        return isinstance(text, str) and bool(Keys(text))
    except WontOpen:
        return False


def _save(data_dir: Path, cfg: dict) -> None:
    cfg = {k: v for k, v in cfg.items() if k != "broken"}
    write_atomic(_path(data_dir), (json.dumps(cfg, indent=1, sort_keys=True) + "\n").encode("utf-8"), mode=0o600)


def _place(data_dir: Path, text: str) -> Path:
    raw = Path((text or "").strip()).expanduser()
    if not (text or "").strip() or not raw.is_absolute():
        raise DomainError(422, "validation_error", "Give the folder's whole address, like /media/usb or E:\\Backups.", field="place")
    if not raw.is_dir():
        raise DomainError(422, "validation_error", f"There's no folder at {raw}. Make it first, or plug the drive in.", field="place")
    if raw.resolve().is_relative_to(Path(data_dir).resolve()):
        raise DomainError(422, "validation_error", "Choose a folder outside lastseen's own data, or it's lost together with it.",
                          field="place")
    return raw


def setup(data_dir: Path, place: str, fresh_key: bool = False) -> dict:
    """Turn the backup on, or point it at another folder. Gives the recovery key only when it makes one: that's the one time."""
    folder = _place(data_dir, place)
    with settings_lock(data_dir):
        cfg = load(data_dir) if read_to_change(_path(data_dir)) is not None else {}
        key = None if cfg.get("key") and not fresh_key else new_key()
        moved = bool(key) or cfg.get("place") != str(folder)
        if key:
            cfg |= {"key": key, "key_checked_at": None}
        vault = Vault(_home(folder, cfg["key"]), Keys(cfg["key"]))
        if not moved and not vault.is_there():
            raise DomainError(422, "validation_error", f"The backup that was in {folder} isn't there now. Is the drive plugged in? To start "
                              "an empty one here anyway, choose “I lost my key”: it gets a key of its own.", field="place")
        try:
            write_atomic(vault.home / "README.txt", README.encode("utf-8"))
            if not vault.is_there():
                write_atomic(vault.home / "vault", vault.keys.seal("vault", FORMAT.encode()))
        except OSError as exc:
            raise DomainError(422, "validation_error", f"lastseen can't write in {folder}: {exc.strerror or exc}.", field="place") from None
        t = iso(now())
        _save(data_dir, cfg | {"on": True, "place": str(folder), "made_at": t, "since": t if moved else cfg.get("since")})
    return {"recovery_key": key}


def turn_off(data_dir: Path) -> None:
    """The backups and the key stay, so turning it on again goes on where it was."""
    with settings_lock(data_dir):
        if read_to_change(_path(data_dir)) is not None:
            _save(data_dir, load(data_dir) | {"on": False})


def check_key(data_dir: Path, typed: str) -> dict:
    """Is the key you kept the right one? Asked for now and then: a key you can't find is no backup."""
    with settings_lock(data_dir):
        cfg = load(data_dir) if read_to_change(_path(data_dir)) is not None else {}
        if not cfg.get("key"):
            raise DomainError(409, "backup_off", "The nightly backup isn't set up yet.")
        try:
            right = Keys(typed).id == Keys(cfg["key"]).id
        except WontOpen as exc:
            raise DomainError(422, "validation_error", str(exc), field="key") from None
        if not right:
            raise DomainError(422, "wrong_key", "That's a recovery key, but not the one for this backup.", field="key")
        _save(data_dir, cfg | {"key_checked_at": iso(now())})
    return {"ok": True}


def _here(cfg: dict, last: dict[str, dict], kind: str) -> dict:
    """How the job went for the folder in use. What an earlier folder or key had says nothing about this one."""
    note = last.get(kind) or {}
    try:
        return note if not cfg["since"] or parse_dt(note["finished_at"]) >= parse_dt(cfg["since"]) else {}
    except (KeyError, TypeError, ValueError):
        return note if "finished_at" not in note else {}


def _older(value: str | None, days: int) -> bool:
    """Longer ago than that, or nonsense, or in the future: then the clock was wrong and it says nothing."""
    try:
        age = now() - parse_dt(value)
    except (TypeError, ValueError, AttributeError):
        return True
    return age > timedelta(days=days) or age < timedelta(days=-1)


def status(data_dir: Path, last: dict[str, dict]) -> dict:
    """For Settings. `last`: how the jobs went. `problem` is a sentence when you should do something."""
    cfg = load(data_dir)
    backup, test = _here(cfg, last, "backup"), _here(cfg, last, "test")
    out = {"on": cfg["on"], "place": cfg["place"], "made_at": cfg["made_at"], "key_checked_at": cfg["key_checked_at"],
           "folder": None, "same_disk": None, "last_ok_at": backup.get("last_ok_at"), "tested_at": test.get("last_ok_at"),
           "missing": int(backup.get("missing") or 0), "check_key": False, "problem": None}
    if cfg["broken"]:
        out["problem"] = "The nightly backup stopped: its settings can't be read any more. Choose the folder again in Settings."
    if not cfg["on"]:
        return out
    place = Path(cfg["place"])
    out["folder"] = str(_home(place, cfg["key"]))
    try:
        out["same_disk"] = place.stat().st_dev == Path(data_dir).stat().st_dev
    except OSError:
        pass
    out["check_key"] = _older(cfg["key_checked_at"] or cfg["made_at"], KEY_DAYS if cfg["key_checked_at"] else 1)

    def why(note: dict) -> str:
        return f": {note.get('detail')}" if note.get("failures") else "."
    if test.get("damaged"):
        out["problem"] = f"The last test restore failed: {test.get('damage')}"
    elif _older(backup.get("last_ok_at") or cfg["made_at"], LATE_DAYS):
        out["problem"] = f"There has been no backup for over {LATE_DAYS} days{why(backup)}"
    elif _older(test.get("last_ok_at") or cfg["since"] or cfg["made_at"], UNTESTED_DAYS):
        out["problem"] = f"The backup hasn't been tested for over {UNTESTED_DAYS} days{why(test)}"
    return out


def due(data_dir: Path, kind: str, last: dict[str, dict]) -> bool:
    """Whether tonight's backup, or this week's test, is wanted (`jobs.py` knows about nights)."""
    cfg = load(data_dir)
    if not cfg["on"]:
        return False
    if kind == "backup":
        return True
    test = _here(cfg, last, "test")
    if not _here(cfg, last, "backup").get("last_ok_at") or not Vault(_home(Path(cfg["place"]), cfg["key"]), Keys(cfg["key"])).is_there():
        return False                                # nothing to test, or the drive is out: that's no failed test
    return bool(test.get("failures")) or _older(test.get("last_ok_at"), TEST_DAYS - 1)


# ── the folder ──────────────────────────────────────────────────────────────
def _home(place: Path, key: str) -> Path:
    return place / f"lastseen-{Keys(key).id}"


class Vault:
    """The sealed files in one backup folder."""

    def __init__(self, home: Path, keys: Keys):
        self.home, self.keys = home, keys

    @classmethod
    def ours(cls, data_dir: Path) -> "Vault":
        cfg = load(data_dir)
        if not cfg["on"]:
            raise DomainError(409, "backup_off", "The nightly backup isn't set up yet.")
        home = _home(Path(cfg["place"]), cfg["key"])
        vault = cls(home, Keys(cfg["key"]))
        vault._must_be_there()
        return vault

    def is_there(self) -> bool:
        return (self.home / "vault").is_file()

    def _must_be_there(self) -> None:
        """The folder is made by `setup` only. On an unplugged drive's empty mount, a backup would quietly fill this disk."""
        if not self.is_there():
            raise DomainError(503, MISSING_PLACE, f"The backup folder {self.home} isn't there. Is the drive plugged in?")

    def _write(self, rel: str, data: bytes) -> None:
        self._must_be_there()                       # every time: a drive can be pulled out halfway
        write_atomic(self.home / rel, self.keys.seal(rel, data))

    def _read(self, rel: str) -> bytes:
        try:
            return self.keys.unseal(rel, patiently((self.home / rel).read_bytes))
        except FileNotFoundError:
            raise BackupError(f"The backup's file {rel} is missing.") from None
        except OSError as exc:                      # a drive that's failing says so when a file is read
            raise BackupError(f"The backup's file {rel} can't be read: {exc.strerror or exc}.") from None
        except WontOpen as exc:
            raise BackupError(f"The backup's file {rel} can't be opened. {exc}") from None

    def _write_file(self, rel: str, path: Path) -> int:
        """A file of any size, in pieces `<rel>.0000`, `<rel>.0001`… Says how many."""
        n = 0
        with open(path, "rb") as fh:
            while (piece := fh.read(PIECE_BYTES)) or not n:
                check_time()
                self._write(f"{rel}.{n:04}", piece)
                n += 1
        return n

    def _read_file(self, rel: str, pieces: int, dest: Path) -> None:
        with open(dest, "wb") as fh:
            for n in range(pieces):
                check_time()
                fh.write(self._read(f"{rel}.{n:04}"))

    def _photo(self, sha: str) -> str:
        name = self.keys.name(f"photo {sha}")
        return f"photos/{name[:2]}/{name}"

    def stamps(self) -> list[str]:
        """The finished backups, oldest first."""
        return sorted((p.parent.name for p in (self.home / "backups").glob("*/manifest") if STAMP.fullmatch(p.parent.name)), key=_nth)

    def manifest(self, stamp: str) -> dict:
        m = json.loads(self._read(f"backups/{stamp}/manifest"))
        if m.get("format") != FORMAT:
            raise BackupError(f"This backup's format is {m.get('format')!r}; this lastseen reads {FORMAT!r}.")
        return m

    # ── making one ──────────────────────────────────────────────────────────
    def back_up(self, data_dir: Path, distrust: bool = False) -> dict:
        """`distrust`: the last test found damage, so look inside every photo kept here and write the damaged ones again."""
        self._forget(photos=False)                  # first: on a full drive, old backups make room for the new one
        stamps = self.stamps()
        try:
            before = self.manifest(stamps[-1]) if stamps else None
        except (BackupError, ValueError):
            before = None                           # damaged: tonight's stands on its own, and the weekly test tells
        there = {p.name for p in (self.home / "photos").glob("*/*") if OURS.fullmatch(p.name) and (not distrust or self._opens(p))}

        def kept(sha: str) -> bool:
            return self.keys.name(f"photo {sha}") in there
        with tempfile.TemporaryDirectory(prefix="lastseen-backup-", ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            snap = take_snapshot(Path(data_dir), tmp_dir, seen={s for s in (before or {}).get("blobs", []) if kept(s)})
            lost = sorted(s for s in {*snap["missing"], *snap["damaged"]} if not kept(s))
            new = 0
            for sha in snap["blobs"]:
                check_time()
                if not kept(sha) and sha not in lost:
                    path = snap["files"][sha]
                    self._write(self._photo(sha), json.dumps({"suffix": path.suffix}).encode() + b"\n" + path.read_bytes())
                    new += 1
            archives = self._archives(Path(data_dir), [] if distrust else (before or {}).get("archives", []))
            settings, same = safe_settings(data_dir), False
            if before and not distrust and self._whole(f"backups/{stamps[-1]}/history", before["pieces"]):
                same = (before["head"], before["blobs"], before["settings"], before["missing"], before["archives"]) == (
                    snap["head"], snap["blobs"], settings, lost, archives)
            stamp = stamps[-1] if same else self._new_stamp()
            if not same:
                bundle = tmp_dir / "world.bundle"
                try:
                    pieces = self._write_file(f"backups/{stamp}/history", bundle)
                    self._write(f"backups/{stamp}/manifest", json.dumps(
                        {"format": FORMAT, **describe_snapshot(snap), "settings": settings, "missing": lost, "archives": archives,
                         "pieces": pieces, "bundle_sha256": sha256_of(bundle)}, sort_keys=True).encode())
                except Exception:
                    _remove(self.home / "backups" / stamp)      # half a history is no use, and it takes up room
                    raise
        self._must_be_there()
        try:
            self._forget()
        except OSError:
            pass                                    # something has a file open: tomorrow, then
        return {"stamp": stamp, "new": not same, "photos": len(snap["blobs"]) - len(lost), "new_photos": new, "missing": lost,
                "items": snap["counts"]["items"]}

    def _archives(self, data_dir: Path, known: list[dict]) -> list[dict]:
        """The histories that were set aside by a squash. A bundle never changes, so each is copied once."""
        have = {(a["name"], a["bytes"]): a for a in known}
        out = []
        for path in sorted((data_dir / "archives").glob("*.bundle")):
            size = path.stat().st_size
            a = have.get((path.name, size))
            if not a or not self._whole(a["file"], a["pieces"]):
                file = f"archives/{self.keys.name(f'archive {path.name} {size}')}"
                a = {"name": path.name, "bytes": size, "file": file, "pieces": self._write_file(file, path)}
            out.append(a)
        return out

    def _whole(self, rel: str, pieces: int) -> bool:
        return all((self.home / f"{rel}.{n:04}").is_file() for n in range(pieces))

    def _opens(self, photo: Path) -> bool:
        check_time()
        try:
            return bool(self._read(f"photos/{photo.parent.name}/{photo.name}"))
        except BackupError:
            return False

    def _new_stamp(self) -> str:
        folders = [p.name for p in (self.home / "backups").glob("*") if STAMP.fullmatch(p.name)]
        return f"{max(map(_nth, folders), default=0) + 1:04}-{now():%Y%m%dT%H%M%S}"

    def _forget(self, photos: bool = True) -> None:
        """Remove old backups, ones that were cut off, and photos that no backup left refers to. Only files lastseen made, and
        of what no backup refers to only what's a day old: with a copied data folder, another computer may be writing it."""
        stamps = self.stamps()
        keep = worth_keeping(stamps)
        for folder in (self.home / "backups").glob("*"):
            if STAMP.fullmatch(folder.name) and folder.name not in keep and (folder.name in stamps or _forgotten(folder)):
                _remove(folder)
        if not photos:
            return
        try:
            manifests = [self.manifest(stamp) for stamp in keep]
            wanted = {self.keys.name(f"photo {s}") for m in manifests for s in m["blobs"]} | {
                Path(a["file"]).name for m in manifests for a in m["archives"]}
        except (BackupError, ValueError, KeyError):
            return                                  # can't tell what it needs, so remove no photo
        for path in (*(self.home / "photos").glob("*/*"), *(self.home / "archives").glob("*")):
            name = path.name.lstrip(".").partition(".")[0]
            if OURS.fullmatch(name) and (name not in wanted or path.name.endswith(".tmp")) and _forgotten(path):
                path.unlink(missing_ok=True)

    # ── getting one back ────────────────────────────────────────────────────
    def restore(self, into: Path, stamp: str | None = None) -> dict:
        stamps = self.stamps()
        if not stamps:
            raise BackupError(f"There's no finished backup in {self.home}.")
        if stamp and stamp not in stamps:
            raise BackupError(f"There's no backup called {stamp}. There are: {', '.join(stamps)}.")
        stamp = stamp or stamps[-1]
        try:
            m = self.manifest(stamp)
            with tempfile.TemporaryDirectory(prefix="lastseen-restore-", ignore_cleanup_errors=True) as tmp:
                bundle = Path(tmp) / "world.bundle"
                self._read_file(f"backups/{stamp}/history", m["pieces"], bundle)
                if sha256_of(bundle) != m["bundle_sha256"]:
                    raise BackupError("The history in it doesn't match its manifest: it's damaged.")
                result = put_back(m, bundle, self._put_photo, into, self._put_archives)
        except BackupError as exc:
            older = stamps[:stamps.index(stamp)]
            hint = f" The one before it is {older[-1]}: add --backup {older[-1]} to try that." if older else ""
            raise type(exc)(f"{exc}{hint}") from None
        try:
            put_settings(Path(into), m["settings"])
        except OSError as exc:                      # the home itself is back, whole and checked
            result["settings_problem"] = f"The reminder choices couldn't be put back: {exc.strerror or exc}."
        return result | {"stamp": stamp, "made_at": m["created_at"], "missing": len(m["missing"])}

    def _put_archives(self, manifest: dict, into: Path) -> None:
        for a in manifest["archives"]:
            if Path(a["name"]).name != a["name"]:
                raise BackupError(f"The backup names a file {a['name']!r}, which it can't hold.")
            (into / "archives").mkdir(exist_ok=True)
            self._read_file(a["file"], a["pieces"], into / "archives" / a["name"])

    def _put_photo(self, sha: str, folder: Path) -> None:
        head, _, data = self._read(self._photo(sha)).partition(b"\n")
        suffix = json.loads(head)["suffix"]
        if suffix not in SUFFIXES or hashlib.sha256(data).hexdigest() != sha:
            raise BackupError(f"The photo {sha} in the backup is damaged.")
        (folder / f"{sha}{suffix}").write_bytes(data)


def _nth(stamp: str) -> int:
    return int(stamp.partition("-")[0])


def _forgotten(path: Path) -> bool:
    try:
        return abs(time.time() - path.stat().st_mtime) > CUT_OFF_S
    except OSError:
        return False


def _remove(folder: Path) -> None:
    """One backup, and only what lastseen put in it."""
    try:
        (folder / "manifest").unlink(missing_ok=True)       # first: without it the rest doesn't count
        for path in folder.iterdir():
            if PIECE.fullmatch(path.name):
                path.unlink(missing_ok=True)
        folder.rmdir()
    except OSError:
        pass                                        # in use, or something of yours is in it


def worth_keeping(stamps: list[str]) -> set[str]:
    """The newest backup of each of the last 7 days, 5 weeks and 12 months that have one. The last one made always stays,
    whatever the clock said."""
    keep, stamps = set(sorted(stamps, key=_nth)[-1:]), sorted(stamps, key=_nth)
    for form, n in (("%Y%m%d", 7), ("%G-%V", 5), ("%Y%m", 12)):
        newest = {f"{datetime.strptime(s.partition('-')[2], '%Y%m%dT%H%M%S'):{form}}": s for s in stamps}
        keep |= set(sorted(newest.values(), key=_nth)[-n:])
    return keep


def safe_settings(data_dir: Path) -> dict:
    """Reminder choices and the label address. Not the webhook, the git remote or the phones: those can hold secrets."""
    cfg = reminders.load_config(data_dir)
    try:
        base = json.loads(read_text(Path(data_dir) / "config" / "labels.json")).get("base")
    except (OSError, ValueError, AttributeError):
        base = None
    chosen = {k: cfg.get(k) for k in SETTINGS}
    chosen["snoozed"] = reminders.active_snoozes(chosen["snoozed"])
    return {"reminders": chosen, "label_base": base}


def put_settings(data_dir: Path, settings: dict) -> None:
    chosen = {k: v for k, v in (settings.get("reminders") or {}).items() if k in SETTINGS}
    write_atomic(reminders.reminders_config_path(data_dir),
                 (json.dumps(reminders.default_config() | chosen, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    if isinstance(settings.get("label_base"), str):
        write_atomic(Path(data_dir) / "config" / "labels.json", (json.dumps({"base": settings["label_base"]}) + "\n").encode("utf-8"))


# ── the jobs, and a restore by hand ─────────────────────────────────────────
def _clear_leftovers() -> None:
    """A program that was killed leaves its temporary copy of your home, unencrypted, behind."""
    for folder in Path(tempfile.gettempdir()).glob("lastseen-*-*"):
        if folder.name.split("-")[1] in ("backup", "test", "restore") and folder.is_dir() and not folder.is_symlink() and _forgotten(folder):
            shutil.rmtree(folder, ignore_errors=True)


def back_up(world, last: dict[str, dict] | None = None) -> dict:
    _clear_leftovers()
    try:
        test = _here(load(world.data_dir), last or {}, "test")
        return Vault.ours(world.data_dir).back_up(world.data_dir, distrust=bool(test.get("damaged")))
    except BackupError as exc:
        raise DomainError(500, "backup_failed", str(exc)) from None
    except OSError as exc:
        raise DomainError(503, "backup_failed", f"The backup couldn't be written: {exc.strerror or exc}.") from None


def test_restore(world) -> dict:
    """Restore the newest backup into a temporary folder, count, and throw it away."""
    vault = Vault.ours(world.data_dir)
    try:
        with tempfile.TemporaryDirectory(prefix="lastseen-test-", ignore_cleanup_errors=True) as tmp:
            return vault.restore(Path(tmp) / "home")
    except CouldntFinish as exc:
        raise DomainError(503, "backup_test_failed", str(exc)) from None
    except BackupError as exc:
        vault._must_be_there()                      # pulled out halfway: that's no damage
        raise DomainError(500, DAMAGED, str(exc)) from None
    except OSError as exc:
        raise DomainError(503, "backup_test_failed", f"The test restore couldn't finish: {exc.strerror or exc}.") from None


def restore_folder(folder: Path, recovery_key: str, into: Path, stamp: str | None = None) -> dict:
    """`folder`: the backup's own folder, or the one it's in."""
    try:
        keys = Keys(recovery_key)
    except WontOpen as exc:
        raise BackupError(str(exc)) from None
    folder = Path(folder).expanduser()
    home = next((h for h in (folder, folder / f"lastseen-{keys.id}") if h.name == f"lastseen-{keys.id}" and h.is_dir()), None)
    if home is None:
        raise BackupError(f"No backup in {folder} belongs to this key.")
    return Vault(home, keys).restore(Path(into).expanduser(), stamp)
