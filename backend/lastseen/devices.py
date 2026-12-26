"""Phones that may use lastseen (spec 054, ADR-0026).

Pairing: the computer shows a one-time code, the phone sends it back with a name and gets its own key in a cookie. Only the
key's hash is kept, in data/config/devices.json: a setting of this computer, outside git and backups.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from .errors import DomainError

COOKIE = "lastseen_device"
COOKIE_AGE = 400 * 24 * 3600                              # the longest Chrome keeps a cookie
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"              # no 0/O, 1/I/L
CODE_SECONDS = 600
MAX_TRIES = 5
MAX_DEVICES = 20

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
        self._tries = 0
        self._devices = self._read()

    def _read(self) -> list[dict]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))["devices"]
            return [d for d in raw if isinstance(d, dict) and all(isinstance(d.get(k), str) for k in ("id", "name", "hash"))]
        except (OSError, ValueError, KeyError, TypeError):
            return []                                      # unreadable: nobody is paired, never everybody

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps({"devices": self._devices}, indent=1) + "\n")
        os.replace(tmp, self.path)

    def list(self) -> list[dict]:
        with self._lock:
            return [{k: d.get(k) for k in ("id", "name", "paired_at", "last_used")} for d in self._devices]

    def new_code(self) -> str:
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        with self._lock:
            self._code, self._tries = (code, self.clock() + CODE_SECONDS), 0
        return f"{code[:4]}-{code[4:]}"

    def pair(self, code: str, name: str, old_key: str | None = None) -> tuple[dict, str]:
        """A device and its key, for the right code. `old_key`: the same phone pairing again replaces itself."""
        name = " ".join(name.split())[:40] or "Phone"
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
            before = self._find(old_key)
            kept = [d for d in self._devices if d is not before]
            if len(kept) >= MAX_DEVICES:
                raise DomainError(409, "too_many_devices", f"lastseen knows {MAX_DEVICES} phones already. Remove one first.")
            self._code = None
            key, today = secrets.token_urlsafe(32), date.today().isoformat()
            device = {"id": secrets.token_hex(4), "name": name, "hash": _hash(key), "paired_at": today, "last_used": today}
            self._devices = [*kept, device]
            self._write()
        return {"id": device["id"], "name": name}, key

    def _find(self, key: str | None) -> dict | None:
        if not key:
            return None
        h = _hash(key)
        return next((d for d in self._devices if hmac.compare_digest(d["hash"], h)), None)

    def knows(self, key: str | None) -> bool:
        with self._lock:
            d = self._find(key)
            if d and d.get("last_used") != date.today().isoformat():
                d["last_used"] = date.today().isoformat()
                try:
                    self._write()
                except OSError:
                    pass                                   # only the "last used" day; the phone is still paired
            return d is not None

    def remove(self, device_id: str) -> None:
        with self._lock:
            kept = [d for d in self._devices if d["id"] != device_id]
            if len(kept) == len(self._devices):
                raise DomainError(404, "not_found", "That phone isn't paired any more.")
            self._devices = kept
            self._write()
