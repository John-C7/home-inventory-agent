"""Tests for TODO Sections 1 & 2:
- Persistent WorldCache LFU warm-up across restarts
- Lossless history archival, optional snapshot squashing (preserving World.rebuild() == Store.snapshot()), orphan blob pruning
- Automated private remote backup sync & encrypted bundles
- Proactive reminder digest, deduplication, and webhook dispatch
- Google Maps Timeline & Calendar .ics export / packing-nudge suggestions
- Multi-person household `By:` trailer & Tailnet remote access / bearer token guard
- Live subprocess stdio MCP server handshake + preview->apply flow
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lastseen import cli
from lastseen import integrations as integrations_module
from lastseen import reminders as reminders_module
from lastseen import sync as sync_module
from lastseen.api import create_app
from lastseen.photos import blob_files, store_photo
from lastseen.service import World
from lastseen.util import now

from .conftest import build_room


# ── 1.1 Persistent cache warm-up across restarts ─────────────────────────────

def test_persistent_cache_stats_survive_restart_and_warm_boot(tmp_path):
    data = tmp_path / "data"
    w1 = World(data)
    ids = build_room(w1)
    passport = w1.create_item({"name": "Passport", "location": ids["shelf"]})["id"]
    w1.search("passport")
    w1.search("passport")
    w1.item_detail(passport)

    saved = w1.save_cache_stats()
    assert saved["query_freq"]["passport"] >= 2
    assert saved["item_freq"][passport] >= 1
    assert w1.cache_stats_path.is_file()
    w1.store.close()

    # Restart a fresh World on the same data_dir: it loads cache-stats.json and warms automatically
    w2 = World(data)
    try:
        stats = w2.cache.stats(w2.repo.fast_head())
        assert stats["cached_queries"] >= 1
        assert any(q["query"] == "passport" for q in stats["top_queries"])
        hits_before = w2.cache.hits
        res = w2.search("passport", limit=10)
        assert res["results"][0]["item"]["id"] == passport
        assert w2.cache.hits > hits_before
    finally:
        w2.store.close()


# ── 1.2 Lossless archival, optional squash & orphan blob pruning ─────────────

def test_archive_history_and_squash_preserves_snapshot(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        iid = w.create_item({"name": "Cordless Drill", "location": ids["shelf"]})["id"]
        w.record_sighting({"item": iid, "location": ids["bag"]})
        w.record_sighting({"item": iid, "location": ids["ntop"]})
        w.record_uses({"items": [iid]})

        snap_before = w.store.snapshot()
        # Exclude `commits` table since squashing collapses multiple commits into 1 snapshot commit
        data_tables = [k for k in snap_before if k != "commits"]
        head_before = w.repo.head()

        bundle_out = tmp_path / "history-backup.bundle"
        res = w.archive_history(out_path=bundle_out, squash=True)
        assert Path(res["bundle"]).is_file()
        assert res["bundle_bytes"] > 0
        assert res["squashed"] is True
        assert res["head_before"] == head_before
        assert res["head_after"] != head_before
        assert w.store.count("commits") == 1

        # Exact invariant: World.rebuild() == Store.snapshot() holds on the squashed repo
        snap_post_squash = w.store.snapshot()
        w.rebuild()
        snap_after = w.store.snapshot()
        assert snap_after == snap_post_squash

        # And every domain record matches pre-squash content (ignoring git commit shas which point to the new snapshot)
        def _strip_shas(obj):
            if isinstance(obj, dict):
                return {k: _strip_shas(v) for k, v in obj.items() if k not in ("commit_sha", "version_commit", "commit")}
            if isinstance(obj, tuple):
                return tuple("<sha>" if (isinstance(x, str) and len(x) in (40, 64) and all(c in "0123456789abcdef" for c in x)) else _strip_shas(x) for x in obj)
            if isinstance(obj, list):
                return [_strip_shas(x) for x in obj]
            return obj

        for table in data_tables:
            assert _strip_shas(snap_after[table]) == _strip_shas(snap_before[table]), f"mismatch in {table}"
    finally:
        w.store.close()


def test_prune_orphan_blobs_dry_run_and_apply(world):
    from PIL import Image
    import io

    def make_jpg(color):
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), color).save(buf, format="JPEG")
        return buf.getvalue()

    ids = build_room(world)
    keep = store_photo(world.blobs, make_jpg((10, 20, 30)))
    orphan = store_photo(world.blobs, make_jpg((200, 100, 50)))
    world.create_item({"name": "Camera", "location": ids["shelf"], "photo": keep["sha"]})
    two_days_ago = time.time() - 2 * 24 * 3600
    for p in blob_files(world.blobs):
        os.utime(p, (two_days_ago, two_days_ago))             # clean-up leaves newer ones (spec 056)

    dry = world.prune_orphan_blobs(dry_run=True)
    assert dry["dry_run"] is True
    assert dry["referenced_count"] == 1
    assert dry["orphan_count"] == 1
    assert dry["orphans"][0]["sha"] == orphan["sha"]

    applied = world.prune_orphan_blobs(dry_run=False)
    assert applied["dry_run"] is False
    assert applied["orphan_count"] == 1
    assert applied["reclaimed_bytes"] > 0
    assert world.prune_orphan_blobs(dry_run=True)["orphan_count"] == 0


# ── 1.3 Private remote backup sync & encrypted bundles ───────────────────────

def test_private_remote_sync_push_and_encrypted_bundle(tmp_path):
    data = tmp_path / "data"
    bare = tmp_path / "private-backup.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)

    w = World(data)
    try:
        ids = build_room(w)
        w.create_item({"name": "Passport", "location": ids["shelf"]})

        # Safety guard blocks public-looking GitHub URL unless confirm_private=True
        with pytest.raises(Exception) as exc:
            sync_module.configure_sync(w, "https://github.com/example/my-home.git")
        assert "confirm_private" in str(getattr(exc.value, "code", exc.value))

        cfg = sync_module.configure_sync(w, str(bare), branch="main", auto_push_on_compact=True)
        assert cfg["configured"] is True
        assert sync_module.sync_status(w)["up_to_date"] is False

        pushed = sync_module.sync_push(w)
        assert pushed["up_to_date"] is True
        assert pushed["last_synced_head"] == w.repo.head()

        # Verify bare remote actually received HEAD
        remote_head = subprocess.run(
            ["git", "--git-dir", str(bare), "rev-parse", "refs/heads/main"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        assert remote_head == w.repo.head()

        # Encrypted bundle round-trip
        enc_path = tmp_path / "world.bundle.enc"
        dec_path = tmp_path / "world.bundle"
        enc_info = sync_module.export_encrypted_bundle(w, enc_path, "super-secret-pass")
        assert enc_path.is_file()
        assert enc_info["bytes"] > 68

        with pytest.raises(Exception):
            sync_module.decrypt_bundle_file(enc_path, dec_path, "wrong-pass")

        sync_module.decrypt_bundle_file(enc_path, dec_path, "super-secret-pass")
        assert dec_path.is_file()
        assert dec_path.read_bytes().startswith((b"# v2 git bundle", b"# v3 git bundle"))
    finally:
        w.store.close()


# ── 2.1 Proactive reminders & webhook dispatch ───────────────────────────────

def test_proactive_reminders_dispatch_and_dedup(world):
    ids = build_room(world)
    world.create_item({
        "name": "AA Batteries",
        "location": ids["shelf"],
        "inventory": {"quantity": 1, "min_quantity": 4, "unit": "pcs"},
    })

    reminders_module.save_config(world.data_dir, {
        "enabled": True,
        "interval_minutes": 30,
        "webhook_url": "https://hooks.example.test/lastseen",
        "min_priority": 3,
    })

    sent_payloads: list[dict] = []

    def fake_sender(url, payload):
        sent_payloads.append({"url": url, "payload": payload})
        return 200

    first = reminders_module.dispatch_reminders(world, sender=fake_sender)
    assert first["delivered"] is True
    assert first["count"] >= 1
    assert len(sent_payloads) == 1
    assert "AA Batteries" in sent_payloads[0]["payload"]["markdown"]

    # Second dispatch with unchanged reminders is deduplicated
    second = reminders_module.dispatch_reminders(world, sender=fake_sender)
    assert second["delivered"] is False
    assert second["skipped_reason"] == "unchanged_digest"
    assert len(sent_payloads) == 1

    # Forced dispatch delivers again
    forced = reminders_module.dispatch_reminders(world, force=True, sender=fake_sender)
    assert forced["delivered"] is True
    assert len(sent_payloads) == 2


# ── 2.2 Google Maps Timeline & Calendar .ics integrations ────────────────────

def test_timeline_and_calendar_integrations(world):
    ids = build_room(world)
    office = world.create_location({"name": "Office", "kind": "virtual"})["id"]
    keys = world.create_item({
        "name": "House Keys",
        "location": ids["shelf"],
        "purchase": {"warranty_until": (now().date() + timedelta(days=30)).isoformat()},
    })["id"]
    world.create_list({"name": "Gym Bag", "items": [keys], "place": ids["bag"]})
    world.create_routine({"name": "Office Commute", "items": [keys], "place": office})

    # Timeline suggestion (read-only, never auto-applied)
    head_before = world.repo.head()
    timeline_payload = {
        "timelineObjects": [
            {
                "placeVisit": {
                    "location": {"name": "Office"},
                    "duration": {"startTimestamp": "2026-10-01T09:00:00Z", "endTimestamp": "2026-10-01T17:00:00Z"},
                }
            },
            {
                "placeVisit": {
                    "location": {"name": "Unknown Cafe"},
                    "duration": {"startTimestamp": "2026-10-01T17:30:00Z"},
                }
            },
        ]
    }
    tl = integrations_module.suggest_from_timeline(world, timeline_payload)
    assert tl["auto_applied"] is False
    assert len(tl["suggestions"]) == 1
    assert tl["suggestions"][0]["matched_place"]["id"] == office
    assert tl["unmatched_count"] == 1
    assert world.repo.head() == head_before

    # Calendar .ics export
    ics = integrations_module.export_calendar_ics(world)
    assert "BEGIN:VCALENDAR" in ics
    assert "Warranty expires: House Keys" in ics
    assert "END:VCALENDAR" in ics

    # Calendar .ics packing/routine suggestions
    sample_ics = (
        "BEGIN:VCALENDAR\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Morning Gym Session\r\n"
        "DTSTART:20261005T070000Z\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Office Sprint Planning\r\n"
        "DTSTART:20261005T100000Z\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    cal = integrations_module.suggest_from_calendar(world, ics_text=sample_ics)
    assert cal["auto_applied"] is False
    assert cal["events_scanned"] == 2
    assert len(cal["suggestions"]) == 2
    assert world.repo.head() == head_before


# ── 2.3 Household `By:` trailer & Tailnet remote access / bearer token ───────

def test_household_by_trailer_and_tailnet_access_api(tmp_path):
    data = tmp_path / "data"
    app = create_app(data_dir=data, allowed_hosts=["*.ts.net"], api_token="secret-tok-123")
    client = TestClient(app, base_url="http://127.0.0.1:8000", headers={"X-Lastseen": "1"})

    # System access endpoint reports Tailscale commands
    acc = client.get("/api/system/access")
    assert acc.status_code == 200
    body = acc.json()
    assert "*.ts.net" in body["allowed_hosts"]
    assert "tailscale serve" in body["tailscale_commands"]["serve"]

    # Write with household actor header records `By: Priya` in git commit & SQLite commits index
    room = client.post("/api/locations", json={"name": "Kitchen", "kind": "room"},
                       headers={"X-Lastseen-Actor": "Priya"}).json()["id"]
    item = client.post("/api/items", json={"name": "Blender", "location": room},
                       headers={"Tailscale-User-Name": "John", "Authorization": "Bearer secret-tok-123"}).json()
    assert item["id"] == "blender"

    commits = app.state.world.store.commits(limit=5)
    assert commits[0]["by"] == "API token"          # what another device calls itself doesn't count (spec 059)
    assert commits[1]["by"] == "Priya"

    # Non-loopback Tailscale host to /api/agent/briefing requires Bearer token when api_token is set
    unauth = client.get("/api/agent/briefing", headers={"Host": "mac.tail1234.ts.net"})
    assert unauth.status_code == 401
    authed = client.get(
        "/api/agent/briefing",
        headers={"Host": "mac.tail1234.ts.net", "Authorization": "Bearer secret-tok-123"},
    )
    assert authed.status_code == 200
    app.state.world.store.close()


# ── 2.4 Live stdio MCP server end-to-end subprocess verification ─────────────

def test_mcp_stdio_live_subprocess_roundtrip(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    ids = build_room(w)
    w.create_item({"name": "Travel Passport", "location": ids["shelf"]})
    w.store.close()

    env = {**os.environ, "LASTSEEN_DATA": str(data)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "lastseen.cli", "--data", str(data), "mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    assert proc.stdin is not None and proc.stdout is not None

    def rpc(req: dict) -> dict:
        proc.stdin.write(json.dumps(req) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        assert line, f"MCP server closed early; stderr={proc.stderr.read() if proc.stderr else ''}"
        return json.loads(line)

    try:
        init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"clientInfo": {"name": "pytest-mcp"}}})
        assert init["result"]["serverInfo"]["name"] == "lastseen-inventory"

        tools = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        names = {t["name"] for t in tools["result"]["tools"]}
        assert {"locate_item", "preview_inventory_action", "apply_inventory_action"} <= names

        loc = rpc({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "locate_item", "arguments": {"query": "Travel Passport"}},
        })
        loc_data = json.loads(loc["result"]["content"][0]["text"])
        assert loc_data["matches"][0]["id"] == "travel-passport"

        prev = rpc({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {
                "name": "preview_inventory_action",
                "arguments": {"action": "set_stock", "item": "travel-passport", "quantity": 2},
            },
        })
        prev_data = json.loads(prev["result"]["content"][0]["text"])
        token = prev_data["token"]

        applied = rpc({
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {
                "name": "apply_inventory_action",
                "arguments": {"token": token, "client_name": "claude"},
            },
        })
        app_data = json.loads(applied["result"]["content"][0]["text"])
        assert app_data["commit"]
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)

    # Verify the live MCP commit landed in git with `Via: mcp claude ...`
    w2 = World(data)
    try:
        detail = w2.item_detail("travel-passport")
        assert detail["inventory"]["quantity"] == 2
        latest = w2.store.commits(limit=1)[0]
        assert (latest["via"] or "").startswith("mcp claude")
    finally:
        w2.store.close()
