"""The nightly encrypted backup (spec 058, ADR-0030): history, photos and safe settings, in a folder you choose.

    <your folder>/lastseen-<key id>/
      README.txt                         how to restore, in plain words
      photos/<2>/<name>                  each photo once; its name says nothing about it
      backups/<when>/history             the whole history, as a git bundle
      backups/<when>/manifest            written last: a backup without one was cut off and doesn't count

Everything but the README is sealed (`crypt.py`) with the recovery key, which is shown once and kept in
`data/config/backup.json`, so that the computer can back up by itself. Once a week a job restores the newest backup into a
temporary folder and counts.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import reminders
from .backup import BackupError, _rmtree, describe_snapshot, put_back, sha256_of, take_snapshot
from .crypt import Keys, WontOpen, new_key
from .errors import DomainError
from .photos import SUFFIXES
from .proc import check_time
from .safefile import read_text, read_to_change, settings_lock, write_atomic
from .util import iso, now, parse_dt

FORMAT = "lastseen-nightly/1"
STAMP = re.compile(r"\d{8}T\d{6}")
TEST_DAYS, LATE_DAYS, KEY_DAYS = 7, 3, 180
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
    ok = isinstance(raw.get("key"), str) and isinstance(raw.get("place"), str)
    return {"on": ok and bool(raw.get("on")), **{k: raw.get(k) if ok else None for k in ("place", "key", "made_at", "key_checked_at")}}


def _save(data_dir: Path, cfg: dict) -> None:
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
        if key:
            cfg |= {"key": key, "key_checked_at": None}
        try:
            write_atomic(_home(folder, cfg["key"]) / "README.txt", README.encode("utf-8"))
        except OSError as exc:
            raise DomainError(422, "validation_error", f"lastseen can't write in {folder}: {exc.strerror or exc}.", field="place") from None
        _save(data_dir, cfg | {"on": True, "place": str(folder), "made_at": iso(now())})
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


def status(data_dir: Path, last: dict[str, dict]) -> dict:
    """For Settings. `last`: how the jobs went. `problem` is a sentence when you should do something."""
    cfg, backup, test = load(data_dir), last.get("backup") or {}, last.get("test") or {}
    out = {"on": cfg["on"], "place": cfg["place"], "made_at": cfg["made_at"], "key_checked_at": cfg["key_checked_at"],
           "folder": None, "same_disk": None, "last_ok_at": backup.get("last_ok_at"), "tested_at": test.get("last_ok_at"),
           "check_key": False, "problem": None}
    if not cfg["on"]:
        return out
    place = Path(cfg["place"])
    out["folder"] = str(_home(place, cfg["key"]))
    try:
        out["same_disk"] = place.stat().st_dev == Path(data_dir).stat().st_dev
    except OSError:
        pass

    def older(value: str | None, days: int) -> bool:
        return now() - parse_dt(value) > timedelta(days=days)
    out["check_key"] = older(cfg["key_checked_at"] or cfg["made_at"], KEY_DAYS if cfg["key_checked_at"] else 1)
    if test.get("failures"):
        out["problem"] = f"The last test restore failed: {test.get('detail')}"
    elif backup.get("failures") and older(backup.get("last_ok_at") or cfg["made_at"], LATE_DAYS):
        out["problem"] = f"There has been no backup for over {LATE_DAYS} days: {backup.get('detail')}"
    return out


def due(data_dir: Path, kind: str, last: dict[str, dict]) -> bool:
    """Whether tonight's backup, or this week's test, is wanted (`jobs.py` knows about nights)."""
    if not load(data_dir)["on"]:
        return False
    if kind == "backup":
        return True
    tested = (last.get("test") or {}).get("last_ok_at")
    return bool((last.get("backup") or {}).get("last_ok_at")) and (
        not tested or (last["test"].get("failures") or 0) > 0 or now() - parse_dt(tested) >= timedelta(days=TEST_DAYS))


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
        if not home.is_dir():                       # never made here: on an unplugged drive's empty mount it'd fill this disk
            raise DomainError(503, "backup_place_missing", f"The backup folder {home} isn't there. Is the drive plugged in?")
        return cls(home, Keys(cfg["key"]))

    def _write(self, rel: str, data: bytes) -> None:
        write_atomic(self.home / rel, self.keys.seal(rel, data))

    def _read(self, rel: str) -> bytes:
        try:
            return self.keys.unseal(rel, (self.home / rel).read_bytes())
        except FileNotFoundError:
            raise BackupError(f"The backup's file {rel} is missing.") from None
        except WontOpen as exc:
            raise BackupError(f"The backup's file {rel} can't be opened. {exc}") from None

    def _photo(self, sha: str) -> str:
        name = self.keys.name(f"photo {sha}")
        return f"photos/{name[:2]}/{name}"

    def stamps(self) -> list[str]:
        """The finished backups, oldest first."""
        return sorted(p.parent.name for p in (self.home / "backups").glob("*/manifest") if STAMP.fullmatch(p.parent.name))

    def manifest(self, stamp: str) -> dict:
        m = json.loads(self._read(f"backups/{stamp}/manifest"))
        if m.get("format") != FORMAT:
            raise BackupError(f"This backup's format is {m.get('format')!r}; this lastseen reads {FORMAT!r}.")
        return m

    # ── making one ──────────────────────────────────────────────────────────
    def back_up(self, data_dir: Path, distrust: bool = False) -> dict:
        """`distrust`: the last test failed, so look inside every photo kept here and write the damaged ones again."""
        stamps = self.stamps()
        try:
            before = self.manifest(stamps[-1]) if stamps else None
        except BackupError:
            before = None                           # damaged: tonight's stands on its own, and the weekly test tells
        there = {p.name for p in (self.home / "photos").glob("*/*") if not distrust or self._opens(p)}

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
            settings, same = safe_settings(data_dir), False
            if before and not distrust and (self.home / "backups" / stamps[-1] / "history").is_file():
                same = (before["head"], before["blobs"], before["settings"], before["missing"]) == (
                    snap["head"], snap["blobs"], settings, lost)
            stamp = stamps[-1] if same else self._new_stamp()
            if not same:
                bundle = tmp_dir / "world.bundle"
                self._write(f"backups/{stamp}/history", bundle.read_bytes())
                self._write(f"backups/{stamp}/manifest", json.dumps(
                    {"format": FORMAT, **describe_snapshot(snap), "settings": settings, "missing": lost,
                     "bundle_sha256": sha256_of(bundle)}, sort_keys=True).encode())
        try:
            self._forget()
        except OSError:
            pass                                    # something has a file open: tomorrow, then
        return {"stamp": stamp, "new": not same, "photos": len(snap["blobs"]) - len(lost), "new_photos": new, "missing": lost,
                "items": snap["counts"]["items"]}

    def _opens(self, photo: Path) -> bool:
        check_time()
        try:
            return bool(self._read(f"photos/{photo.parent.name}/{photo.name}"))
        except BackupError:
            return False

    def _new_stamp(self) -> str:
        t = now()
        while (self.home / "backups" / f"{t:%Y%m%dT%H%M%S}").exists():
            t += timedelta(seconds=1)
        return f"{t:%Y%m%dT%H%M%S}"

    def _forget(self) -> None:
        """Remove old backups, ones that were cut off, and photos that no backup left refers to."""
        stamps = self.stamps()
        keep = worth_keeping(stamps)
        backups = self.home / "backups"
        for folder in backups.iterdir():
            if folder.is_dir() and STAMP.fullmatch(folder.name) and folder.name not in keep:
                (folder / "manifest").unlink(missing_ok=True)       # first: without it the rest doesn't count
                _rmtree(folder)
        try:
            wanted = {self.keys.name(f"photo {s}") for stamp in keep for s in self.manifest(stamp)["blobs"]}
        except (BackupError, ValueError, OSError):
            return                                  # can't tell what it needs, so remove no photo
        for path in (self.home / "photos").glob("*/*"):
            if path.name not in wanted:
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
                bundle.write_bytes(self._read(f"backups/{stamp}/history"))
                if sha256_of(bundle) != m["bundle_sha256"]:
                    raise BackupError("The history in it doesn't match its manifest: it's damaged.")
                result = put_back(m, bundle, self._put_photo, into)
        except BackupError as exc:
            older = stamps[:stamps.index(stamp)]
            hint = f" The one before it is {older[-1]}: add --backup {older[-1]} to try that." if older else ""
            raise BackupError(f"{exc}{hint}") from None
        put_settings(Path(into), m["settings"])
        return result | {"stamp": stamp, "made_at": m["created_at"], "missing": len(m["missing"])}

    def _put_photo(self, sha: str, folder: Path) -> None:
        head, _, data = self._read(self._photo(sha)).partition(b"\n")
        suffix = json.loads(head)["suffix"]
        if suffix not in SUFFIXES or hashlib.sha256(data).hexdigest() != sha:
            raise BackupError(f"The photo {sha} in the backup is damaged.")
        (folder / f"{sha}{suffix}").write_bytes(data)


def worth_keeping(stamps: list[str]) -> set[str]:
    """The newest backup of each of the last 7 days, 5 weeks and 12 months that have one."""
    keep: set[str] = set()
    for form, n in (("%Y%m%d", 7), ("%G-%V", 5), ("%Y%m", 12)):
        newest = {f"{datetime.strptime(s, '%Y%m%dT%H%M%S'):{form}}": s for s in sorted(stamps)}
        keep |= set(sorted(newest.values())[-n:])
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
def back_up(world, last_test: dict | None = None) -> dict:
    try:
        return Vault.ours(world.data_dir).back_up(world.data_dir, distrust=bool((last_test or {}).get("failures")))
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
    except BackupError as exc:
        raise DomainError(500, "backup_test_failed", str(exc)) from None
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
