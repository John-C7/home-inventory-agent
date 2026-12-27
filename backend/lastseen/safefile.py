"""Writing the files git doesn't keep: photos and settings (spec 056, ADR-0028).

A file is always the old one or the new one, because it's written beside its place and then moved over it. Settings that are
read, changed and written back do it under one lock that all programs share.
"""
from __future__ import annotations

import os
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from . import worldrepo

_IN_USE_S = 5.0      # Windows won't move or open a file for the moment another program has it open


def _patiently(act):
    deadline = time.monotonic() + _IN_USE_S
    while True:
        try:
            return act()
        except PermissionError:
            if os.name != "nt" or time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def write_atomic(path: Path, data: bytes, mode: int = 0o666) -> None:
    """Put `data` in `path`, whole or not at all. `mode` is for a new file, less the umask."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")     # its own name: two writers never share one
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _patiently(lambda: os.replace(tmp, path))
    finally:
        tmp.unlink(missing_ok=True)


def read_text(path: Path) -> str:
    return _patiently(lambda: Path(path).read_text(encoding="utf-8"))


@contextmanager
def locked(path: Path) -> Iterator[None]:
    """One holder at a time, across threads and programs. Not re-entrant, and nothing slow belongs inside."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = worldrepo._grab(path, time.monotonic() + worldrepo._FILE_LOCK_TIMEOUT_S)
    try:
        yield
    finally:
        worldrepo._let_go(fh)


def settings_lock(data_dir: Path):
    """Held from reading a settings file in `data/config` until it's written back."""
    return locked(Path(data_dir) / "config" / ".settings.lock")
