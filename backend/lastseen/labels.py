"""Where a phone finds this lastseen (spec 037, ADR-0024): the address that QR labels start with.

It's a setting of this computer, not part of the home: it lives in data/config/labels.json, outside git and backups.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from .errors import DomainError
from .guard import LOOPBACK, name_allowed

MAX_BASE = 100


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / "config" / "labels.json"


def clean_base(value: str | None) -> str | None:
    """ "https://mac.tail1.ts.net/" → "https://mac.tail1.ts.net". Only an address: no path, sign-in, query or fragment."""
    raw = (value or "").strip()
    if not raw:
        return None
    bad = DomainError(422, "validation_error", "Give an address like https://my-mac.tail1234.ts.net, without anything after it.",
                      field="base")
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        raise bad from None
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host or parts.username is not None or parts.query or parts.fragment \
            or parts.path not in ("", "/") or any(c.isspace() or not c.isprintable() for c in raw):
        raise bad
    name = f"[{host}]" if ":" in host else host
    base = f"{parts.scheme}://{name}{f':{port}' if port else ''}"
    if len(base) > MAX_BASE:
        raise DomainError(422, "validation_error", f"That address is over {MAX_BASE} characters: too long for a label.", field="base")
    return base


def reach(base: str | None, allowed: tuple[str, ...]) -> str | None:
    """Can a phone open it? `loopback`: only this computer can. `not_allowed`: lastseen would turn it away. Else `ok`."""
    if not base:
        return None
    host = urlsplit(base).hostname or ""
    if host in LOOPBACK or host.startswith("127."):
        return "loopback"
    return "ok" if name_allowed(host, allowed) else "not_allowed"


def load(data_dir: Path, allowed: tuple[str, ...]) -> dict:
    try:
        raw = json.loads(_path(data_dir).read_text(encoding="utf-8"))
        base = clean_base(raw.get("base")) if isinstance(raw, dict) else None
    except (OSError, ValueError, AttributeError, DomainError):
        base = None
    return {"base": base, "reach": reach(base, allowed)}


def save(data_dir: Path, value: str | None, allowed: tuple[str, ...]) -> dict:
    base = clean_base(value)
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"base": base}) + "\n", encoding="utf-8")
    return load(data_dir, allowed)
