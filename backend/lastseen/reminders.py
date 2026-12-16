"""Proactive reminders & scheduled nudge delivery (TODO 2.1).

Evaluates `world.reminders()` on demand, via CLI (`lastseen remind --dispatch`), via API
(`POST /api/reminders/dispatch`), or via an optional background scheduler thread.
Settings and delivery history live in `data/config/reminders.json` (outside `data/world`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .errors import DomainError
from .util import iso, now

log = logging.getLogger("lastseen.reminders")


def reminders_config_path(data_dir: Path) -> Path:
    return Path(data_dir) / "config" / "reminders.json"


def default_config() -> dict[str, Any]:
    return {
        "enabled": False,
        "interval_minutes": 60,
        "webhook_url": None,
        "min_priority": 3,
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
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            base.update(raw)
    except (OSError, ValueError):
        pass
    return base


def save_config(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config(data_dir)
    if "enabled" in patch and patch["enabled"] is not None:
        cfg["enabled"] = bool(patch["enabled"])
    if "interval_minutes" in patch and patch["interval_minutes"] is not None:
        val = int(patch["interval_minutes"])
        if not 5 <= val <= 10_080:
            raise DomainError(422, "validation_error", "interval_minutes must be between 5 and 10080.")
        cfg["interval_minutes"] = val
    if "min_priority" in patch and patch["min_priority"] is not None:
        val = int(patch["min_priority"])
        if not 1 <= val <= 6:
            raise DomainError(422, "validation_error", "min_priority must be between 1 (urgent) and 6 (all).")
        cfg["min_priority"] = val
    if "webhook_url" in patch:
        url = (patch["webhook_url"] or "").strip() or None
        if url and not (url.startswith("http://") or url.startswith("https://")):
            raise DomainError(422, "validation_error", "webhook_url must start with http:// or https://.")
        cfg["webhook_url"] = url
    _write_config(data_dir, cfg)
    return cfg


def _write_config(data_dir: Path, cfg: dict[str, Any]) -> None:
    path = reminders_config_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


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


def _post_webhook(url: str, payload: dict[str, Any], timeout: float = 10.0) -> int:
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
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — validated http/https webhook URL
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

    post_fn = sender or _post_webhook
    try:
        status_code = post_fn(target_url, digest)
    except (urllib.error.URLError, OSError, RuntimeError) as exc:
        raise DomainError(502, "webhook_failed", f"Reminder webhook delivery failed: {exc}") from None

    sent_at = iso(now())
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
    return digest | {
        "delivered": True,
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

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            cfg = load_config(self.world.data_dir)
            wait_s = max(60, int(cfg.get("interval_minutes") or 60) * 60)
            if cfg.get("enabled") and cfg.get("webhook_url"):
                try:
                    dispatch_reminders(self.world)
                except Exception as exc:  # noqa: BLE001
                    log.warning("Scheduled reminder dispatch failed: %s", exc)
            self._stop.wait(wait_s)
