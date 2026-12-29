"""Tests for Track 1 backlog backend spec (001-history-reminders-sync-backend.md).

Covers:
- B-001: History `via=any`, exact/prefix matching, `by` actor filtering & validation, `snapshot()` parity
- B-002: Reminder `muted_kinds`, per-item snoozing, pure-read config pruning, `checkup_due` location metadata
- B-003: Zero-write encrypted `.bundle.enc` download endpoint & validation
- B-004 (backend): Container & inventory metadata on `PlaceView` rows
"""
from __future__ import annotations

import json
import re
from datetime import timedelta

import pytest

from lastseen import reminders as reminders_module
from lastseen import sync as sync_module
from lastseen.api import create_app
from lastseen.errors import DomainError
from lastseen.service import World
from lastseen.store import SCHEMA_VERSION
from lastseen.util import iso, now

from .conftest import app_client, build_room


# ── B-001: History `via` / `by` filtering & `snapshot()` parity ──────────────

def test_commits_via_any_exact_and_prefix(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        item_id = w.create_item({"name": "Passport", "location": ids["shelf"]})["id"]

        with w.repo.via("journal 0123456789ab"):
            sha_journal = w.record_sighting({"item": item_id, "location": ids["bag"]})["commit"]
        with w.repo.via("mcp claude deadbeef"):
            sha_mcp = w.record_sighting({"item": item_id, "location": ids["ntop"]})["commit"]
        with w.repo.via("agent helper 12345678"):
            sha_agent = w.record_sighting({"item": item_id, "location": ids["shelf"]})["commit"]
        sha_manual = w.record_sighting({"item": item_id, "location": ids["bag"]})["commit"]

        # Exact bare prefix ("mcp") and look-alike prefix ("mcp2 foo") directly in SQLite index
        # to verify Store.commits uses `via = ? OR via LIKE ?` rather than `LIKE 'mcp%'`.
        with w.store._lock, w.store.conn:
            w.store._put_commit({
                "sha": "a" * 40,
                "at": iso(now()),
                "kind": "move",
                "subject": "seen: bare-mcp",
                "body": "",
                "event": None,
                "items": [item_id],
                "places": [ids["bag"]],
                "files": [],
                "via": "mcp",
            })
            w.store._put_commit({
                "sha": "b" * 40,
                "at": iso(now()),
                "kind": "move",
                "subject": "seen: lookalike-mcp2",
                "body": "",
                "event": None,
                "items": [item_id],
                "places": [ids["bag"]],
                "files": [],
                "via": "mcp2 foo",
            })

        total_counts = w.commits()["counts"]
        any_res = w.commits(via="any", limit=50)
        any_shas = {c["sha"] for c in any_res["commits"]}
        assert {sha_journal, sha_mcp, sha_agent, "a" * 40, "b" * 40}.issubset(any_shas)
        assert sha_manual not in any_shas
        assert any_res["counts"] == total_counts

        mcp_shas = {c["sha"] for c in w.commits(via="mcp", limit=50)["commits"]}
        assert mcp_shas == {sha_mcp, "a" * 40}
        assert "b" * 40 not in mcp_shas

        assert {c["sha"] for c in w.commits(via="journal")["commits"]} == {sha_journal}
        assert {c["sha"] for c in w.commits(via="agent")["commits"]} == {sha_agent}

        with pytest.raises(DomainError) as exc:
            w.commits(via="robot")
        assert exc.value.status == 422
        assert exc.value.code == "validation_error"
    finally:
        w.store.close()


def test_commits_via_any_empty_returns_full_counts(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        w.create_item({"name": "Watch", "location": ids["shelf"]})
        full = w.commits()
        res = w.commits(via="any")
        assert res["commits"] == []
        assert res["next"] is None
        assert res["counts"] == full["counts"]
    finally:
        w.store.close()


def test_commits_by_filter_and_validation(tmp_path):
    data = tmp_path / "data"
    client = app_client(create_app(data, web_dist=tmp_path / "no-dist", api_token="tok"))
    try:
        r_room = client.post("/api/locations", json={"name": "Hall", "kind": "room", "parent": "home"})
        assert r_room.status_code == 201
        hall = r_room.json()["id"]

        r_item = client.post(
            "/api/items",
            json={"name": "Keys", "location": hall},
            headers={"X-Lastseen-Actor": "Priya"},
        )
        assert r_item.status_code == 201
        item_id = r_item.json()["id"]

        r_move_john = client.post(
            "/api/sightings",
            json={"item": item_id, "location": hall},
            headers={"Tailscale-User-Name": "John", "Authorization": "Bearer tok"},
        )
        assert r_move_john.status_code == 201
        sha_john = r_move_john.json()["commit"]

        with client.app.state.world.repo.via("mcp claude abcdef12"), client.app.state.world.repo.by("Priya"):
            sha_priya_mcp = client.app.state.world.record_sighting({"item": item_id, "location": hall})["commit"]

        all_commits = client.get("/api/commits").json()["commits"]
        priya_commits = client.get("/api/commits", params={"by": "Priya"}).json()["commits"]
        assert len(priya_commits) == 2
        assert all(c["by"] == "Priya" for c in priya_commits)

        john_commits = client.get("/api/commits", params={"by": "John"}).json()["commits"]
        assert [c["sha"] for c in john_commits] == [sha_john]

        # Empty and whitespace-only `by` mean unfiltered
        assert len(client.get("/api/commits", params={"by": ""}).json()["commits"]) == len(all_commits)
        assert len(client.get("/api/commits", params={"by": "   "}).json()["commits"]) == len(all_commits)

        # Intersect `via=any` and `by=Priya`
        both = client.get("/api/commits", params={"via": "any", "by": "Priya"}).json()["commits"]
        assert [c["sha"] for c in both] == [sha_priya_mcp]

        # Reject invalid `by`
        assert client.get("/api/commits", params={"by": "bad\nheader"}).status_code == 422
        assert client.get("/api/commits", params={"by": "x" * 65}).status_code == 422
        assert client.get("/api/commits", params={"via": "robot"}).status_code == 422
    finally:
        client.app.state.world.store.close()


def test_snapshot_includes_by_and_survives_rebuild(tmp_path):
    assert SCHEMA_VERSION == "12"
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        with w.repo.by("Priya"):
            item_id = w.create_item({"name": "Laptop", "location": ids["shelf"]})["id"]
        with w.repo.by("John"):
            w.record_sighting({"item": item_id, "location": ids["bag"]})

        before = w.store.snapshot()
        assert before["commits"]
        assert len(before["commits"][0]) == 15
        by_sha = {c["sha"]: c["by"] for c in w.store.commits(limit=100)}
        for row in before["commits"]:
            assert row[14] == by_sha[row[0]]
        assert {"Priya", "John"}.issubset({row[14] for row in before["commits"]})

        w.rebuild()
        after = w.store.snapshot()
        assert after == before
    finally:
        w.store.close()


# ── B-002: Reminder `muted_kinds`, snoozing & `checkup_due` location ─────────

def test_reminders_muted_kinds_and_snooze_api(tmp_path):
    data = tmp_path / "data"
    client = app_client(create_app(data, web_dist=tmp_path / "no-dist"))
    w = client.app.state.world
    try:
        ids = build_room(w)
        sam = w.create_location({"name": "Sam", "kind": "person", "parent": "home"})["id"]
        past_dt = now() - timedelta(days=40)

        # low_stock
        batteries = w.create_item({
            "name": "AA Batteries",
            "location": ids["shelf"],
            "inventory": {"quantity": 1, "min_quantity": 4, "unit": "pcs"},
        })["id"]
        # checkup_due (at confirmable spot)
        passport = w.create_item({
            "name": "Passport",
            "importance": "critical",
            "location": ids["shelf"],
        }, when=past_dt)["id"]
        # checkup_due (at person location -> location_id must be None)
        drill = w.create_item({
            "name": "Cordless Drill",
            "importance": "critical",
            "inventory": {"check_every_days": 10},
        })["id"]
        w.lend({"item": drill, "person": sam, "direction": "out"}, when=past_dt)
        # out_of_place
        keys = w.create_item({
            "name": "House Keys",
            "home": ids["shelf"],
            "location": ids["bag"],
        }, when=past_dt)["id"]
        # warranty_expiring
        w.create_item({
            "name": "Toaster",
            "location": ids["ntop"],
            "purchase": {"warranty_until": (now().date() + timedelta(days=10)).isoformat()},
        })

        cfg_path = reminders_module.reminders_config_path(data)
        assert not cfg_path.exists()

        # Pure read when config is missing
        r0 = client.get("/api/reminders")
        assert r0.status_code == 200
        assert not cfg_path.exists()
        assert client.get("/api/reminders/config").status_code == 200
        assert not cfg_path.exists()

        d0 = r0.json()
        assert d0["hidden_count"] == 0
        items_by_key = {(x["kind"], x["item_id"]): x for x in d0["items"]}

        passport_check = items_by_key[("checkup_due", passport)]
        assert passport_check["location_id"] == ids["shelf"]
        assert passport_check["location_phrase"]

        drill_check = items_by_key[("checkup_due", drill)]
        assert drill_check["location_id"] is None
        assert drill_check["location_phrase"]

        assert ("out_of_place", keys) in items_by_key
        assert ("low_stock", batteries) in items_by_key

        # Mute out_of_place
        r_mute = client.patch("/api/reminders/config", json={"muted_kinds": ["out_of_place"]})
        assert r_mute.status_code == 200
        assert r_mute.json()["muted_kinds"] == ["out_of_place"]

        d_muted = client.get("/api/reminders").json()
        assert d_muted["hidden_count"] == 1
        assert all(x["kind"] != "out_of_place" for x in d_muted["items"])

        # Unrelated PATCH preserves muted_kinds
        r_prio = client.patch("/api/reminders/config", json={"min_priority": 2})
        assert r_prio.status_code == 200
        assert r_prio.json()["muted_kinds"] == ["out_of_place"]
        assert r_prio.json()["min_priority"] == 2

        # Invalid muted_kinds rejected without modifying existing config
        assert client.patch("/api/reminders/config", json={"muted_kinds": ["nope"]}).status_code == 422
        assert client.patch("/api/reminders/config", json={"muted_kinds": "low_stock"}).status_code == 422
        assert client.get("/api/reminders/config").json()["muted_kinds"] == ["out_of_place"]

        # Snooze low_stock:<batteries> for 24h
        r_snz = client.post(
            "/api/reminders/snooze",
            json={"kind": "low_stock", "item_id": batteries, "hours": 24},
        )
        assert r_snz.status_code == 200
        assert f"low_stock:{batteries}" in r_snz.json()["snoozed"]

        d_snz = client.get("/api/reminders").json()
        assert d_snz["hidden_count"] == 2
        assert all(not (x["kind"] == "low_stock" and x["item_id"] == batteries) for x in d_snz["items"])

        # Excluded from build_digest() now, reappears after expiry
        dig_now = reminders_module.build_digest(w, min_priority=6)
        assert all(not (x["kind"] == "low_stock" and x["item_id"] == batteries) for x in dig_now["reminders"])
        dig_later = reminders_module.build_digest(w, min_priority=6, at=now() + timedelta(hours=25))
        assert any(x["kind"] == "low_stock" and x["item_id"] == batteries for x in dig_later["reminders"])

        # include_hidden=1 shows all with hidden_count == 0
        d_all = client.get("/api/reminders", params={"include_hidden": "1"}).json()
        assert d_all["hidden_count"] == 0
        assert d_all["total"] == d0["total"]

        # Validation errors on snooze
        assert client.post("/api/reminders/snooze", json={"kind": "nope", "item_id": batteries}).status_code == 422
        assert client.post("/api/reminders/snooze", json={"kind": "low_stock", "item_id": ""}).status_code == 422
        assert client.post("/api/reminders/snooze", json={"kind": "low_stock", "item_id": batteries, "hours": 0}).status_code == 422
        assert client.post("/api/reminders/snooze", json={"kind": "low_stock", "item_id": batteries, "hours": 2161}).status_code == 422
        assert client.post("/api/reminders/snooze", json={"kind": "low_stock", "item_id": batteries, "hours": True}).status_code == 422

        # Pure read does NOT rewrite reminders.json even when it holds expired / malformed snoozes
        cfg_on_disk = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg_on_disk["snoozed"]["checkup_due:expired"] = iso(now() - timedelta(hours=2))
        cfg_on_disk["snoozed"]["checkup_due:bad"] = "not-a-timestamp"
        raw_written = json.dumps(cfg_on_disk, indent=2, sort_keys=True) + "\n"
        cfg_path.write_text(raw_written, encoding="utf-8")
        mtime_before = cfg_path.stat().st_mtime_ns

        pub = client.get("/api/reminders/config").json()
        assert "checkup_due:expired" not in pub["snoozed"]
        assert "checkup_due:bad" not in pub["snoozed"]
        assert f"low_stock:{batteries}" in pub["snoozed"]
        assert client.get("/api/reminders").status_code == 200
        assert cfg_path.stat().st_mtime_ns == mtime_before
        assert cfg_path.read_text(encoding="utf-8") == raw_written

        # Clearing snooze (and clearing an absent key) is idempotent and prunes expired/bad entries
        r_clr = client.post(
            "/api/reminders/snooze",
            json={"kind": "low_stock", "item_id": batteries, "clear": True},
        )
        assert r_clr.status_code == 200
        assert r_clr.json()["snoozed"] == {}
        assert client.post(
            "/api/reminders/snooze",
            json={"kind": "low_stock", "item_id": "nonexistent", "clear": True},
        ).status_code == 200

        # Clearing muted_kinds with [] restores all reminders
        assert client.patch("/api/reminders/config", json={"muted_kinds": []}).json()["muted_kinds"] == []
        d_restored = client.get("/api/reminders").json()
        assert d_restored["hidden_count"] == 0
        assert d_restored["total"] == d0["total"]
    finally:
        w.store.close()


# ── B-003: Passphrase-encrypted `.bundle.enc` download endpoint ──────────────

def _snapshot_tree(root):
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_encrypted_bundle_download_roundtrip_and_zero_data_writes(tmp_path):
    data = tmp_path / "data"
    client = app_client(create_app(data, web_dist=tmp_path / "no-dist"))
    w = client.app.state.world
    try:
        ids = build_room(w)
        w.create_item({"name": "Camera", "location": ids["shelf"]})
        w.store.conn.commit()

        before = _snapshot_tree(data)
        passphrase = "correct horse battery"
        res = client.post("/api/storage/sync/encrypted-bundle", json={"passphrase": passphrase})
        assert res.status_code == 200
        assert res.headers["content-type"] == "application/octet-stream"
        assert re.fullmatch(
            r'attachment; filename="lastseen-world-\d{8}\.bundle\.enc"',
            res.headers["content-disposition"],
        )
        assert res.headers["cache-control"] == "no-store"

        plaintext = sync_module.decrypt_bytes(res.content, passphrase)
        assert plaintext.startswith((b"# v2 git bundle", b"# v3 git bundle"))

        after = _snapshot_tree(data)
        assert after == before
    finally:
        w.store.close()


def test_encrypted_bundle_validation_and_empty_world(tmp_path):
    data = tmp_path / "data"
    client = app_client(create_app(data, web_dist=tmp_path / "no-dist"))
    w = client.app.state.world
    try:
        short = "tiny"
        r_short = client.post("/api/storage/sync/encrypted-bundle", json={"passphrase": short})
        assert r_short.status_code == 422
        assert short not in r_short.text

        long_pw = "p" * 257
        r_long = client.post("/api/storage/sync/encrypted-bundle", json={"passphrase": long_pw})
        assert r_long.status_code == 422
        assert long_pw not in r_long.text
    finally:
        w.store.close()

    # Empty world repo (no commits) -> 409 empty_world
    class _EmptyRepo:
        def head(self):
            return None

    class _EmptyWorld:
        def __init__(self):
            import threading
            self._lock = threading.Lock()
            self.repo = _EmptyRepo()

    with pytest.raises(DomainError) as exc:
        sync_module.build_encrypted_bundle_bytes(_EmptyWorld(), "valid-passphrase")
    assert exc.value.status == 409
    assert exc.value.code == "empty_world"


# ── B-004 (backend): Container & inventory metadata in PlaceView ─────────────

def test_place_view_exposes_container_and_inventory_metadata(world):
    ids = build_room(world)
    box = world.create_item({
        "name": "Cable Box",
        "location": ids["desk"],
        "is_container": True,
    })["id"]
    live_child = world.create_item({
        "name": "USB-C Cable",
        "location": ids["desk"],
        "container": box,
    })["id"]
    archived_child = world.create_item({
        "name": "Old HDMI Cable",
        "location": ids["desk"],
        "container": box,
    })["id"]
    world.archive_item(archived_child)

    inv = {
        "quantity": 2,
        "min_quantity": 4,
        "unit": "pcs",
        "check_every_days": 30,
        "condition": "fair",
    }
    consumable = world.create_item({
        "name": "AAA Batteries",
        "location": ids["desk"],
        "inventory": inv,
    })["id"]

    view = world.place_view(ids["desk"])
    by_id = {r["id"]: r for r in view["items"]}

    assert by_id[box]["is_container"] is True
    assert by_id[box]["contents_count"] == 1
    assert by_id[box]["container"] is None
    assert by_id[box]["inventory"] is None

    assert by_id[live_child]["is_container"] is False
    assert by_id[live_child]["contents_count"] == 0
    assert by_id[live_child]["container"] == box
    assert by_id[live_child]["inventory"] is None

    assert by_id[consumable]["is_container"] is False
    assert by_id[consumable]["contents_count"] == 0
    assert by_id[consumable]["container"] is None
    assert by_id[consumable]["inventory"] == inv
