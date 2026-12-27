"""Proactive reminders & scheduled nudge delivery (TODO 2.1).

Evaluates `world.reminders()` on demand, via CLI (`lastseen remind --dispatch`), via API
(`POST /api/reminders/dispatch`), or via an optional background scheduler thread.
Settings and delivery history live in `data/config/reminders.json` (outside `data/world`).
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import os
import socket
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .errors import DomainError
from .safefile import read_text, read_to_change, settings_lock, write_atomic
from .util import iso, now, parse_dt
from .worldrepo import WorldWriteError

log = logging.getLogger("lastseen.reminders")
WEBHOOK_MASK = "•••"
ALLOW_PRIVATE_WEBHOOKS_ENV = "LASTSEEN_ALLOW_PRIVATE_WEBHOOKS"
REMINDER_KINDS = ("overdue_loan", "low_stock", "checkup_due", "out_of_place", "warranty_expiring")
DEFAULT_SNOOZE_HOURS = 168
MAX_SNOOZE_HOURS = 2160


def active_snoozes(snoozed: Any, at: datetime | None = None) -> dict[str, str]:
    """Return only unexpired `<kind>:<item_id> -> ISO UTC expiry` entries relative to `at or now()`."""
    if not isinstance(snoozed, dict):
        return {}
    ref = at or now()
    active: dict[str, str] = {}
    for key, raw_until in snoozed.items():
        if not isinstance(key, str) or ":" not in key or not isinstance(raw_until, str):
            continue
        try:
            until_dt = parse_dt(raw_until)
        except (TypeError, ValueError):
            continue
        if until_dt > ref:
            active[key] = raw_until
    return active


def _normalize_muted_kinds(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        raise DomainError(422, "validation_error", "muted_kinds must be a list of reminder kinds.")
    out: list[str] = []
    for k in raw:
        if not isinstance(k, str) or k not in REMINDER_KINDS:
            raise DomainError(
                422, "validation_error",
                f"Each muted kind must be one of {', '.join(REMINDER_KINDS)}.",
            )
        if k not in out:
            out.append(k)
    return out


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def validate_webhook_url(url: str, *, resolve_dns: bool = True, fail_on_dns_error: bool = False) -> str:
    """Validate that `url` is an http(s) URL and (unless explicitly allowed) does not target
    private, loopback, link-local, reserved, multicast, or unspecified addresses."""
    raw = (url or "").strip()
    if not raw:
        raise DomainError(422, "validation_error", "webhook_url must start with http:// or https://.")
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError:
        raise DomainError(422, "validation_error", "webhook_url is not a valid URL.") from None
    if parts.scheme not in ("http", "https") or not host:
        raise DomainError(422, "validation_error", "webhook_url must start with http:// or https://.")
    if os.environ.get(ALLOW_PRIVATE_WEBHOOKS_ENV) == "1":
        return raw
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        raise DomainError(422, "validation_error", "webhook_url cannot target a private or loopback address.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip):
            raise DomainError(422, "validation_error", "webhook_url cannot target a private, loopback, or link-local address.")
        return raw
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
        except OSError as exc:
            if fail_on_dns_error:
                raise DomainError(422, "validation_error", f"webhook_url hostname could not be resolved: {exc}") from None
            return raw
        for info in infos:
            addr = info[4][0]
            try:
                resolved = ipaddress.ip_address(addr.split("%", 1)[0])
            except ValueError:
                continue
            if _is_blocked_ip(resolved):
                raise DomainError(422, "validation_error", "webhook_url cannot resolve to a private, loopback, or link-local address.")
    return raw


def mask_webhook_url(url: str | None) -> str | None:
    raw = (url or "").strip()
    if not raw:
        return None
    try:
        parts = urlsplit(raw)
    except ValueError:
        return WEBHOOK_MASK
    if not parts.scheme or not parts.netloc:
        return WEBHOOK_MASK
    return f"{parts.scheme}://{parts.netloc}/{WEBHOOK_MASK}"


def public_config(data_dir_or_cfg: Path | str | dict[str, Any], at: datetime | None = None) -> dict[str, Any]:
    """Return reminders config with `webhook_url` masked, `webhook_configured` boolean,
    normalized `muted_kinds`, and only active (unexpired) `snoozed` entries. Pure read."""
    cfg = load_config(Path(data_dir_or_cfg)) if isinstance(data_dir_or_cfg, (Path, str)) else dict(data_dir_or_cfg)
    raw_url = (cfg.get("webhook_url") or "").strip() or None
    out = dict(cfg)
    out["webhook_url"] = mask_webhook_url(raw_url)
    out["webhook_configured"] = bool(raw_url)
    raw_muted = cfg.get("muted_kinds") if isinstance(cfg.get("muted_kinds"), list) else []
    out["muted_kinds"] = list(dict.fromkeys(k for k in raw_muted if isinstance(k, str) and k in REMINDER_KINDS))
    out["snoozed"] = active_snoozes(cfg.get("snoozed"), at=at)
    return out


def reminders_config_path(data_dir: Path) -> Path:
    return Path(data_dir) / "config" / "reminders.json"


def default_config() -> dict[str, Any]:
    return {
        "enabled": False,
        "interval_minutes": 60,
        "webhook_url": None,
        "min_priority": 3,
        "muted_kinds": [],
        "snoozed": {},
        "last_sent_at": None,
        "last_digest_hash": None,
        "history": [],
    }


def load_config(data_dir: Path) -> dict[str, Any]:
    path = reminders_config_path(data_dir)
    base = default_config()
    if not path.is_file():
        return base
    try:
        raw = json.loads(read_text(path))
        if isinstance(raw, dict):
            base.update(raw)
    except (OSError, ValueError):
        pass
    return base


def _load_to_change(data_dir: Path) -> dict[str, Any]:
    """Call with `settings_lock` held."""
    return default_config() | (read_to_change(reminders_config_path(data_dir)) or {})


def save_config(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    if "enabled" in patch and patch["enabled"] is not None:
        changes["enabled"] = bool(patch["enabled"])
    if "interval_minutes" in patch and patch["interval_minutes"] is not None:
        val = int(patch["interval_minutes"])
        if not 5 <= val <= 10_080:
            raise DomainError(422, "validation_error", "interval_minutes must be between 5 and 10080.")
        changes["interval_minutes"] = val
    if "min_priority" in patch and patch["min_priority"] is not None:
        val = int(patch["min_priority"])
        if not 1 <= val <= 6:
            raise DomainError(422, "validation_error", "min_priority must be between 1 (urgent) and 6 (all).")
        changes["min_priority"] = val
    if "webhook_url" in patch:
        raw_patch = (patch["webhook_url"] or "").strip()
        if WEBHOOK_MASK in raw_patch:
            pass  # keep existing URL when the masked placeholder is echoed back
        elif not raw_patch:
            changes["webhook_url"] = None
        else:
            validate_webhook_url(raw_patch, resolve_dns=True, fail_on_dns_error=False)
            changes["webhook_url"] = raw_patch
    if "muted_kinds" in patch and patch["muted_kinds"] is not None:
        changes["muted_kinds"] = _normalize_muted_kinds(patch["muted_kinds"])
    with settings_lock(data_dir):
        cfg = _load_to_change(data_dir) | changes
        cfg["snoozed"] = active_snoozes(cfg.get("snoozed"))
        _write_config(data_dir, cfg)
    return cfg


def set_snooze(
    data_dir: Path,
    kind: str,
    item_id: str,
    *,
    hours: int = DEFAULT_SNOOZE_HOURS,
    clear: bool = False,
    at: datetime | None = None,
) -> dict[str, Any]:
    """Set or clear a snooze for `<kind>:<item_id>` in `data/config/reminders.json`."""
    if kind not in REMINDER_KINDS:
        raise DomainError(422, "validation_error", f"kind must be one of {', '.join(REMINDER_KINDS)}.")
    clean_id = (item_id or "").strip()
    if not clean_id or len(clean_id) > 120:
        raise DomainError(422, "validation_error", "item_id must be a non-empty string (at most 120 characters).")
    if not clear and (isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= MAX_SNOOZE_HOURS):
        raise DomainError(422, "validation_error", f"hours must be a whole number between 1 and {MAX_SNOOZE_HOURS}.")
    ref = at or now()
    with settings_lock(data_dir):
        cfg = _load_to_change(data_dir)
        snoozed = active_snoozes(cfg.get("snoozed"), at=ref)
        key = f"{kind}:{clean_id}"
        if clear:
            snoozed.pop(key, None)
        else:
            snoozed[key] = iso(ref + timedelta(hours=hours))
        cfg["snoozed"] = snoozed
        _write_config(data_dir, cfg)
    return cfg


def _write_config(data_dir: Path, cfg: dict[str, Any]) -> None:
    """Call with `settings_lock` held."""
    write_atomic(reminders_config_path(data_dir), (json.dumps(cfg, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def build_digest(world, min_priority: int = 3, at: datetime | None = None) -> dict[str, Any]:
    """Filter reminders by priority (1=highest .. 6=lowest) and build a deduplicatable digest."""
    rem = world.reminders(at=at)
    items = [r for r in rem.get("items", []) if int(r.get("priority", 6)) <= min_priority]
    sig_parts = [f"{r.get('kind')}:{r.get('item_id')}:{r.get('title')}" for r in items]
    digest_hash = hashlib.sha256("\n".join(sig_parts).encode("utf-8")).hexdigest()[:16]
    if not items:
        summary = "All clear — no home inventory reminders need attention right now."
    else:
        summary = f"{len(items)} home inventory reminder{'s' if len(items) != 1 else ''} need attention."
    lines = [f"- [{r['kind']}] {r['title']} — {r['detail']}" for r in items[:20]]
    markdown = f"**{summary}**\n" + ("\n".join(lines) if lines else "")
    return {
        "generated_at": iso(at or now()),
        "min_priority": min_priority,
        "count": len(items),
        "digest_hash": digest_hash,
        "summary": summary,
        "markdown": markdown,
        "reminders": items,
    }


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_webhook_url(newurl, resolve_dns=True, fail_on_dns_error=False)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _post_webhook(url: str, payload: dict[str, Any], timeout: float = 10.0) -> int:
    validate_webhook_url(url, resolve_dns=True, fail_on_dns_error=False)
    # Include `text` and `content` keys so Slack, Discord, ntfy, and generic webhooks render nicely.
    wire = {
        "source": "lastseen",
        "text": payload["markdown"],
        "content": payload["markdown"],
        "summary": payload["summary"],
        "count": payload["count"],
        "digest_hash": payload["digest_hash"],
        "generated_at": payload["generated_at"],
        "reminders": payload["reminders"],
    }
    data = json.dumps(wire, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "lastseen-reminders/1"},
        method="POST",
    )
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    with opener.open(req, timeout=timeout) as resp:  # noqa: S310 — validated http/https webhook URL
        return int(getattr(resp, "status", 200))


def dispatch_reminders(
    world,
    *,
    webhook_url: str | None = None,
    min_priority: int | None = None,
    dry_run: bool = False,
    force: bool = False,
    sender=None,
) -> dict[str, Any]:
    """Evaluate reminders and optionally deliver them to the configured webhook."""
    cfg = load_config(world.data_dir)
    prio = int(min_priority if min_priority is not None else cfg["min_priority"])
    target_url = (webhook_url or cfg.get("webhook_url") or "").strip() or None
    digest = build_digest(world, min_priority=prio)

    if digest["count"] == 0 and not force:
        return digest | {"delivered": False, "skipped_reason": "no_reminders", "webhook_url": target_url}
    if not force and cfg.get("last_digest_hash") == digest["digest_hash"]:
        return digest | {"delivered": False, "skipped_reason": "unchanged_digest", "webhook_url": target_url}
    if dry_run or not target_url:
        reason = "dry_run" if dry_run else "no_webhook_configured"
        return digest | {"delivered": False, "skipped_reason": reason, "webhook_url": target_url}

    if sender is None:
        validate_webhook_url(target_url, resolve_dns=True, fail_on_dns_error=False)
    post_fn = sender or _post_webhook
    try:
        status_code = post_fn(target_url, digest)
    except (urllib.error.URLError, OSError, RuntimeError) as exc:
        raise DomainError(502, "webhook_failed", f"Reminder webhook delivery failed: {exc}") from None

    sent_at = iso(now())
    recorded = True
    try:
        with settings_lock(world.data_dir):
            cfg = _load_to_change(world.data_dir)    # read again: you may have snoozed something while it was on its way
            cfg["last_sent_at"] = sent_at
            cfg["last_digest_hash"] = digest["digest_hash"]
            history = list(cfg.get("history") or [])
            history.insert(0, {
                "sent_at": sent_at,
                "count": digest["count"],
                "digest_hash": digest["digest_hash"],
                "status_code": status_code,
            })
            cfg["history"] = history[:25]
            _write_config(world.data_dir, cfg)
    except (OSError, WorldWriteError) as exc:       # it was delivered: don't answer as if nothing happened
        log.warning("Reminder was delivered but couldn't be noted, so it may be sent again: %s", exc)
        recorded = False
    return digest | {
        "delivered": True,
        "recorded": recorded,
        "status_code": status_code,
        "sent_at": sent_at,
        "webhook_url": target_url,
    }


class ReminderScheduler:
    """Optional daemon thread that dispatches reminders on `interval_minutes` when enabled."""

    def __init__(self, world) -> None:
        self.world = world
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="lastseen-reminders", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=timeout)
        self._thread = None

    def _initial_wait_seconds(self) -> float:
        cfg = load_config(self.world.data_dir)
        interval_s = max(60, int(cfg.get("interval_minutes") or 60) * 60)
        if not (cfg.get("enabled") and cfg.get("webhook_url")):
            return interval_s
        last = cfg.get("last_sent_at")
        if not last:
            return interval_s
        try:
            elapsed = (now() - parse_dt(last)).total_seconds()
            return max(0.0, interval_s - elapsed)
        except (ValueError, TypeError):
            return interval_s

    def _run(self) -> None:
        wait_s = self._initial_wait_seconds()
        while not self._stop.wait(wait_s):
            cfg = load_config(self.world.data_dir)
            wait_s = max(60, int(cfg.get("interval_minutes") or 60) * 60)
            if cfg.get("enabled") and cfg.get("webhook_url"):
                try:
                    dispatch_reminders(self.world)
                except Exception as exc:  # noqa: BLE001
                    log.warning("Scheduled reminder dispatch failed: %s", exc)
