"""Small helpers shared by every module: slugs, time, ids, text normalisation."""
from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata
from datetime import datetime, timedelta

from .errors import DomainError

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def slugify(text: str, prefix: str = "x") -> str:
    """An ASCII id: ids are file names in the world repo and must pass `SAFE_PATH`. A name with no
    Latin letters or digits ("ключи", "钥匙") gets `<prefix>-<6 hex>` from a hash of the name, so
    each one is distinct and stable (SC-040-15)."""
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    slug = _NON_ALNUM.sub("-", ascii_text.lower()).strip("-")
    if slug:
        return slug
    folded = " ".join((text or "").split()).lower()
    return f"{prefix}-{hashlib.sha1(folded.encode('utf-8')).hexdigest()[:6]}"


def now() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def parse_dt(value: str | datetime) -> datetime:
    """ISO-8601 → aware datetime. Naive input is taken as local time."""
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt.replace(microsecond=0)


def parse_when(value: str | datetime, field: str) -> datetime:
    """`parse_dt` for request input: a malformed value is a 422 that names the field (SC-040-06)."""
    try:
        return parse_dt(value)
    except (TypeError, ValueError):
        raise DomainError(422, "validation_error",
                          f"{field} is an ISO date-time like 2026-10-01T08:15.", field=field) from None


def iso(dt: datetime) -> str:
    return dt.isoformat()


def new_id(prefix: str, at: datetime) -> str:
    return f"{prefix}_{at:%Y%m%dT%H%M%S}_{secrets.token_hex(3)}"


def human_time(dt: datetime) -> str:
    """'Thu 1 Oct 2026, 21:40' in the machine's local time zone."""
    local = dt.astimezone()
    return f"{local:%a} {local.day} {local:%b %Y, %H:%M}"


def ago_words(value: str | datetime, at: datetime | None = None) -> str:
    """"just now", "5 min ago", "3 h ago", "21 d ago", "3 mo ago": the dashboard's `ago()` (format.ts)."""
    then = parse_dt(value) if isinstance(value, str) else value
    half_up = lambda x: int(x + 0.5)            # JavaScript's Math.round, not Python's banker's rounding  # noqa: E731
    mins = max(0, half_up(((at or now()) - then).total_seconds() / 60))
    if mins < 1:
        return "just now"
    if mins < 60:
        return f"{mins} min ago"
    hours = half_up(mins / 60)
    if hours < 36:
        return f"{hours} h ago"
    days = half_up(hours / 24)
    return f"{days} d ago" if days < 60 else f"{half_up(days / 30)} mo ago"


def hours_between(a: datetime, b: datetime) -> float:
    return (b - a) / timedelta(hours=1)


# ── text normalisation for search and category suggestion ──────────────────

def fold(text: str) -> str:
    """Lower-case, strip accents, turn punctuation into spaces. Letters of every script are kept:
    only the generic combining accents (U+0300–U+036F) are dropped, so "Schlüssel" → "schlussel"
    while "ключи", "钥匙" and "चाबी" (whose vowel signs are marks too) stay searchable."""
    out = []
    for ch in unicodedata.normalize("NFKD", text or ""):
        if "\u0300" <= ch <= "\u036f":
            continue
        out.append(ch.lower() if ch.isalnum() or unicodedata.category(ch)[0] == "M" else " ")
    return " ".join("".join(out).split())


def tokens(text: str) -> list[str]:
    return fold(text).split()


def stem(token: str) -> str:
    """Tiny plural folding: chargers→charger, keys→key, glasses→glasse (both sides fold alike)."""
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


def local_day(value: str | datetime) -> str:
    """The machine-local calendar day of a timestamp, as YYYY-MM-DD."""
    return parse_dt(value).astimezone().date().isoformat()
