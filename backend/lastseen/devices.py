"""Phones that may use lastseen (spec 054, ADR-0026).

Pairing: the computer shows a one-time code, the phone sends it back with a name and gets its own key: a browser in
a cookie, the phone app in the answer, to send as `Authorization: Bearer`. Only the key's hash is kept, in data/config/devices.json: a setting of this computer, outside git and backups.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from .errors import DomainError
from .safefile import locked, read_text, read_to_change, settings_lock, write_atomic
from .worldrepo import SAFE_BY, WorldWriteError

COOKIE = "lastseen_device"
COOKIE_AGE = 400 * 24 * 3600                              # the longest Chrome keeps a cookie
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"              # no 0/O, 1/I/L
CODE_SECONDS = 600
MAX_TRIES = 5
MAX_DEVICES = 20
API_TOKEN_NAME = "API token"                              # who signs what a script with the token changes: no phone's name

BAD_CODE = "That code doesn't work. It may be mistyped, used or over 10 minutes old. Show a new one on your computer."


def tidy_code(value: str) -> str:
    return "".join(c for c in value.upper() if c.isalnum())


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Devices:
    def __init__(self, data_dir: Path, clock: Callable[[], float] = time.monotonic):
        self.path = Path(data_dir) / "config" / "devices.json"
        self.clock = clock
        self._lock = threading.Lock()
        self._code: tuple[str, float] | None = None
        self._code_of: str | None = None
        self.on_code: Callable[[str], None] = lambda code: None      # a server with several homes has to know whose it is (spec 065)
        self._tries = 0
        self._devices: list[dict] = []
        self._seen: tuple | None = None                  # which version of the file `_devices` came from
        self._refresh()

    @staticmethod
    def _valid(raw) -> list[dict]:
        rows = raw.get("devices") if isinstance(raw, dict) else None
        out: list[dict] = []
        for d in rows if isinstance(rows, list) else []:
            if isinstance(d, dict) and all(isinstance(d.get(k), str) for k in ("id", "name", "hash")):
                out.append(d | {"name": Devices._own_name(d["name"], out)})     # spec 054 kept names as they were typed
        return out

    def _stamp(self) -> tuple | None:
        try:
            s = self.path.stat()
        except FileNotFoundError:
            return None
        return (s.st_mtime_ns, s.st_size, s.st_ino)

    def _refresh(self) -> None:
        """Pick up what another program wrote, so a phone removed there stays removed here. Never waits: it runs on every
        request a phone makes."""
        try:
            stamp = self._stamp()
            if stamp == self._seen:
                return
            raw = None if stamp is None else json.loads(read_text(self.path, patience=0))
        except ValueError:
            raw = None                                     # unreadable: nobody is paired, never everybody
        except OSError:
            return                                         # in use just now: the next request looks again
        self._devices, self._seen = self._valid(raw), stamp

    @contextmanager
    def _changing(self) -> Iterator[None]:
        """Read the file, change it, write it, with no other program in between."""
        with settings_lock(self.path.parent.parent):
            self._devices = self._valid(read_to_change(self.path))
            yield

    def _write(self, **how) -> None:
        write_atomic(self.path, (json.dumps({"devices": self._devices}, indent=1) + "\n").encode("utf-8"), mode=0o600, **how)
        self._seen = self._stamp()

    def list(self) -> list[dict]:
        with self._lock:
            self._refresh()
            return [{k: d.get(k) for k in ("id", "name", "paired_at", "last_used")} for d in self._devices]

    def new_code(self, account: str | None = None) -> str:
        """`account`: who shows it, on a server with accounts. What pairs with it goes when they go."""
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        with self._lock:
            self._code, self._tries = (code, self.clock() + CODE_SECONDS), 0
            self._code_of = account
        self.on_code(code)
        return f"{code[:4]}-{code[4:]}"

    def pair(self, code: str, name: str, old_key: str | None = None) -> tuple[dict, str]:
        """A device and its key, for the right code. `old_key`: the same phone pairing again replaces itself."""
        with self._lock:
            wanted = self._code
            if not wanted or self.clock() > wanted[1]:
                self._code = None
                raise DomainError(403, "bad_code", BAD_CODE)
            if not hmac.compare_digest(tidy_code(code).encode(), wanted[0].encode()):
                self._tries += 1
                if self._tries >= MAX_TRIES:
                    self._code = None
                raise DomainError(403, "bad_code", BAD_CODE)
            with self._changing():
                before = self._find(old_key)
                kept = [d for d in self._devices if d is not before]
                if len(kept) >= MAX_DEVICES:
                    raise DomainError(409, "too_many_devices", f"lastseen knows {MAX_DEVICES} phones already. Remove one first.")
                self._code = None
                name = self._own_name(name, kept)
                key, today = secrets.token_urlsafe(32), date.today().isoformat()
                device = {"id": secrets.token_hex(4), "name": name, "hash": _hash(key), "paired_at": today, "last_used": today}
                if self._code_of:
                    device["account"] = self._code_of
                self._devices = [*kept, device]
                self._write()
        return {"id": device["id"], "name": name}, key

    @staticmethod
    def _own_name(name: str, others: list[dict]) -> str:
        """The name signs what the device changes, so it's written in a way git's trailers can hold, and no two share one."""
        base = " ".join("".join(c if SAFE_BY.fullmatch(c) else " " for c in name).split())[:40].strip() or "Phone"
        taken, n, out = {API_TOKEN_NAME.casefold(), *(d["name"].casefold() for d in others)}, 2, base
        while out.casefold() in taken:
            out, n = f"{base} {n}", n + 1
        return out

    def rename(self, device_id: str, name: str) -> dict:
        with self._lock, self._changing():
            device = next((d for d in self._devices if d["id"] == device_id), None)
            if device is None:
                raise DomainError(404, "not_found", "That phone isn't paired any more.")
            device["name"] = self._own_name(name, [d for d in self._devices if d is not device])
            self._write()
            return {"id": device_id, "name": device["name"]}

    def _find(self, key: str | None) -> dict | None:
        if not key:
            return None
        h = _hash(key)
        return next((d for d in self._devices if hmac.compare_digest(d["hash"], h)), None)

    def knows(self, key: str | None) -> bool:
        return self.who(key) is not None

    def who(self, key: str | None) -> dict | None:
        """The device this key belongs to, `{id, name}`."""
        with self._lock:
            self._refresh()
            d = self._find(key)
            if d and d.get("last_used") != date.today().isoformat():
                self._note_use(d["id"])
            return {"id": d["id"], "name": d["name"], **({"account": d["account"]} if d.get("account") else {})} if d else None

    def _note_use(self, device_id: str) -> None:
        """Only the "last used" day, so it is skipped rather than waited for: the phone is paired either way."""
        try:
            with locked(self.path.parent / ".settings.lock", wait=0):
                devices = self._valid(json.loads(read_text(self.path, patience=0)))
                for d in devices:
                    if d["id"] == device_id:
                        d["last_used"] = date.today().isoformat()
                        self._devices = devices
                        self._write(patience=0)
        except (OSError, ValueError, WorldWriteError):
            pass

    def remove(self, device_id: str) -> None:
        with self._lock, self._changing():
            kept = [d for d in self._devices if d["id"] != device_id]
            if len(kept) == len(self._devices):
                raise DomainError(404, "not_found", "That phone isn't paired any more.")
            self._devices = kept
            self._write()

    def has_code(self) -> bool:
        """One is on someone's screen just now."""
        with self._lock:
            return self._code is not None and self.clock() <= self._code[1]

    def remove_of(self, account: str) -> None:
        """All that were paired with a code this account showed."""
        with self._lock, self._changing():
            kept = [d for d in self._devices if d.get("account") != account]
            if len(kept) != len(self._devices):
                self._devices = kept
                self._write()
            if self._code_of == account:
                self._code = None
