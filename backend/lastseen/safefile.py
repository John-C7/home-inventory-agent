"""Writing the files git doesn't keep: photos and settings (spec 056, ADR-0028).

A file is always the old one or the new one, because it's written beside its place and then moved over it. Settings that are
read, changed and written back do it under one lock that all programs share.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import worldrepo

log = logging.getLogger("lastseen")
_IN_USE_S = 5.0      # Windows won't move or open a file for the moment another program has it open


def patiently(act, patience: float = _IN_USE_S):
    """Do `act`, trying again while Windows says another program has the file open."""
    deadline = time.monotonic() + patience
    while True:
        try:
            return act()
        except PermissionError:
            if os.name != "nt" or time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def write_atomic(path: Path, data: bytes, mode: int = 0o666, patience: float = _IN_USE_S) -> None:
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
        patiently(lambda: os.replace(tmp, path), patience)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass                                 # clean-up removes it later; don't hide why the write failed


def read_text(path: Path, patience: float = _IN_USE_S) -> str:
    # utf-8-sig: Windows PowerShell and Notepad may put a mark at the start of a file you edit by hand.
    return patiently(lambda: Path(path).read_text(encoding="utf-8-sig"), patience)


def read_to_change(path: Path) -> dict[str, Any] | None:
    """A settings file that is about to be written back. None if there isn't one. If it can't be read, the OSError goes up,
    so defaults never take its place. If it isn't settings any more, it's kept beside its place and None is returned."""
    try:
        text = read_text(path)
        raw = json.loads(text)
        if isinstance(raw, dict):
            return raw
    except FileNotFoundError:
        return None
    except ValueError:
        pass
    kept = path.with_name(f"{path.name}.broken-{time.strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(2)}")
    patiently(lambda: os.replace(path, kept))
    log.warning("lastseen: %s couldn't be understood. It was kept as %s and a new one was started.", path.name, kept.name)
    return None


@contextmanager
def locked(path: Path, wait: float | None = None) -> Iterator[None]:
    """One holder at a time, across threads and programs. Not re-entrant, and nothing slow belongs inside."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = worldrepo._grab(path, time.monotonic() + (worldrepo._FILE_LOCK_TIMEOUT_S if wait is None else wait))
    try:
        yield
    finally:
        worldrepo._let_go(fh)


def settings_lock(data_dir: Path):
    """Held from reading a settings file in `data/config` until it's written back."""
    return locked(Path(data_dir) / "config" / ".settings.lock")
