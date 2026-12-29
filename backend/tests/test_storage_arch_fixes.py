"""Tests for storage, concurrency, caching, indexing, reminders SSRF, and auth hardening fixes."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lastseen import reminders as reminders_module
from lastseen.api import create_app
from lastseen.cache import WorldCache
from lastseen.errors import DomainError
from lastseen.service import World
from lastseen.store import SCHEMA_VERSION
from lastseen.util import iso, now
from lastseen.worldrepo import SAFE_BY, WorldRepo

from .conftest import build_room


# ── 1. Cross-process file lock, fast_head(), sync_if_stale() ────────────────

def test_file_lock_is_reentrant_and_excludes_other_process(tmp_path):
    repo_root = tmp_path / "repo"
    repo = WorldRepo(repo_root)
    repo.init()

    # Re-entrant nesting inside the same thread never deadlocks
    with repo.file_lock():
        with repo.file_lock():
            with repo.transaction("world: init") as tx:
                tx.write_text("README.md", "hello\n")
            assert tx.sha

    lock_file = repo_root / ".git" / "lastseen.lock"
    assert lock_file.is_file()
    assert lock_file.stat().st_size >= 1

    # Another process holding the lock blocks a second acquirer until released
    code = (
        "import pathlib, time\n"
        "from lastseen.worldrepo import WorldRepo\n"
        f"r = WorldRepo(pathlib.Path({str(repo_root)!r}))\n"
        "with r.file_lock():\n"
        "    print('LOCKED', flush=True)\n"
        "    time.sleep(0.35)\n"
        "    print('UNLOCKING', flush=True)\n"
    )
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    proc = subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        assert proc.stdout is not None
        assert proc.stdout.readline().strip() == "LOCKED"
        t0 = time.monotonic()
        with repo.file_lock():
            elapsed = time.monotonic() - t0
        assert elapsed >= 0.25
        proc.wait(timeout=10)
        assert proc.returncode == 0
    finally:
        if proc.poll() is None:
            proc.kill()


def test_fast_head_detects_external_commits_and_packed_refs(tmp_path):
    repo_root = tmp_path / "repo"
    r1 = WorldRepo(repo_root)
    r1.init()
    with r1.transaction("world: c1") as tx1:
        tx1.write_text("README.md", "v1\n")
    assert r1.fast_head() == tx1.sha

    # External writer advances HEAD; r1.fast_head() notices immediately without calling r1.head()
    r2 = WorldRepo(repo_root)
    with r2.transaction("world: c2") as tx2:
        tx2.write_text("README.md", "v2\n")
    assert tx2.sha != tx1.sha
    assert r1.fast_head() == tx2.sha

    # Pack refs so loose ref disappears; fast_head() still reads packed-refs cleanly
    r1.compact()
    assert r1.fast_head() == tx2.sha

    # Detached HEAD works too
    r1.git("checkout", "-q", "--detach", tx1.sha)
    assert r1.fast_head() == tx1.sha


def test_sync_if_stale_incremental_and_squash_rebuild_and_noop(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        passport = w.create_item({"name": "Passport", "location": ids["shelf"]})["id"]
        assert w.sync_if_stale() is False

        # External pure-git commit (simulates another process writing git before SQLite)
        ext_repo = WorldRepo(data / "world")
        item_doc = ext_repo.read_yaml(f"items/{passport}.yaml")
        item_doc["notes"] = "updated externally"
        with ext_repo.transaction("item: external note edit") as tx:
            tx.write_yaml(f"items/{passport}.yaml", item_doc)
        ext_sha = tx.sha
        assert ext_sha != w.store.head()

        # Incremental sync refreshes SQLite projection, commits table, search index, and cache
        assert w.sync_if_stale() is True
        assert w.store.head() == ext_sha
        assert w.item_detail(passport)["notes"] == "updated externally"
        assert w.store.commit(ext_sha) is not None
        snap_inc = w.store.snapshot()
        w.rebuild()
        assert w.store.snapshot() == snap_inc

        # Diverged / squashed history falls back to full rebuild cleanly
        bundle_out = tmp_path / "hist.bundle"
        sq = ext_repo.archive_history(bundle_out, squash=True)
        assert sq["head_after"] != ext_sha
        assert w.sync_if_stale() is True
        assert w.store.head() == sq["head_after"]
        assert w.store.count("commits") == 1
        assert w.item_detail(passport)["notes"] == "updated externally"

        # Another World instance committing to both git & SQLite reloads in-memory state
        w2 = World(data)
        try:
            new_room = w2.create_location({"name": "Attic", "kind": "room"})["id"]
        finally:
            w2.store.close()
        assert new_room not in w.locations
        assert w.sync_if_stale() is True
        assert new_room in w.locations
        assert w.sync_if_stale() is False
    finally:
        w.store.close()


# ── 2. archive_history(squash=True) & --root indexing ───────────────────────

def test_archive_squash_stages_only_world_paths_and_indexes_root_commit(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        drill = w.create_item({"name": "Cordless Drill", "location": ids["shelf"]})["id"]
        w.record_sighting({"item": drill, "location": ids["bag"]})

        stray = w.repo.root / "STRAY_UNTRACKED.tmp"
        stray.write_text("do not commit me\n", encoding="utf-8")

        bundle_out = tmp_path / "archive.bundle"
        res = w.archive_history(out_path=bundle_out, squash=True)
        assert res["squashed"] is True
        assert stray.exists()

        # Stray file outside WORLD_PATHS must NOT be committed into the snapshot commit
        files_in_head = w.repo.git("show", "--name-only", "--format=", "HEAD").splitlines()
        assert "STRAY_UNTRACKED.tmp" not in files_in_head
        assert f"items/{drill}.yaml" in files_in_head

        # `--root` in describe() and record_commits() populates commit_sha, files, items, places
        w.rebuild()
        commits = w.store.commits(limit=10)
        assert len(commits) == 1
        root_commit = commits[0]
        assert root_commit["sha"] == res["head_after"]
        assert f"items/{drill}.yaml" in root_commit["files"]
        assert drill in root_commit["items"]
        assert ids["shelf"] in root_commit["places"]
        assert ids["bag"] in root_commit["places"]

        sightings = w.store.all_sightings()
        assert sightings
        assert all(s["commit"] == res["head_after"] for s in sightings)
    finally:
        w.store.close()


# ── 3. WorldCache projection-head race, record_freq, and 60s bucket ─────────

def test_cache_keyed_on_store_head_and_warm_cache_no_freq_inflation(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    try:
        ids = build_room(w)
        passport = w.create_item({"name": "Passport", "location": ids["shelf"]})["id"]

        # Direct WorldCache test for record_freq=False
        c = WorldCache()
        c.get_query("sha1", 1, "passport", 10, lambda: {"ok": True}, record_freq=False)
        assert c.query_freq["passport"] == 0
        c.get_query("sha1", 1, "passport", 10, lambda: {"ok": True}, record_freq=True)
        assert c.query_freq["passport"] == 1

        # Pre-projection git commit does NOT change _index_commit cache head or poison cache
        w.search("passport")
        w.search("passport")
        pre_head = w.store.head()
        assert w.cache.head == pre_head
        w.save_cache_stats()
        w.store.close()

        # Reload: warm_cache() warms cached_queries without inflating query_freq or item_freq
        # (create_item calls item_detail once -> 1, plus 2x search -> 3)
        w2 = World(data)
        try:
            freq_after_warm = dict(w2.cache.query_freq)
            item_freq_after_warm = dict(w2.cache.item_freq)
            assert freq_after_warm["passport"] == 2
            assert item_freq_after_warm.get(passport, 0) == 3

            # Calling warm_cache() again leaves frequencies untouched
            warmed = w2.warm_cache(top_queries=8)
            assert warmed["head"] == w2.store.head()
            assert dict(w2.cache.query_freq) == freq_after_warm
            assert dict(w2.cache.item_freq) == item_freq_after_warm

            # External git commit without SQLite update doesn't break store-head cache key
            ext = WorldRepo(data / "world")
            with ext.transaction("world: empty-note") as tx:
                tx.write_text("README.md", "updated readme\n")
            # `_index_commit` must not jump cache.head ahead of store.head()
            w2._index_commit(tx.sha)
            assert w2.cache.head == w2.store.head()
        finally:
            w2.store.close()
    finally:
        if w.store._conns:
            w.store.close()


# ── 4. SQLite SCHEMA_VERSION and scaling indexes ───────────────────────────

def test_schema_v11_indexes_and_upgrade_from_v10(tmp_path):
    assert SCHEMA_VERSION == "12"
    data = tmp_path / "data"
    w = World(data)
    try:
        idx_names = {
            r["name"]
            for r in w.store.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        }
        expected = {
            "sightings_commit",
            "checks_commit",
            "uses_commit",
            "laundry_commit",
            "events_commit",
            "searches_commit",
            "loans_commit",
            "sightings_location",
            "items_active_loc",
        }
        assert expected <= idx_names
        assert w.store.get_meta("schema") == SCHEMA_VERSION
    finally:
        w.store.close()

    # Simulate an older v10 DB missing the new indexes
    db = sqlite3.connect(data / "lastseen.db")
    db.execute("UPDATE meta SET value='10' WHERE key='schema'")
    db.execute("DROP INDEX IF EXISTS sightings_commit")
    db.execute("DROP INDEX IF EXISTS items_active_loc")
    db.commit()
    db.close()

    w2 = World(data)
    try:
        assert w2.store.get_meta("schema") == SCHEMA_VERSION
        idx_after = {
            r["name"]
            for r in w2.store.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        }
        assert "sightings_commit" in idx_after
        assert "items_active_loc" in idx_after
    finally:
        w2.store.close()


# ── 5. ReminderScheduler lifespan, SSRF guard & webhook redaction ───────────

def test_reminders_ssrf_guard_and_redaction_and_lifespan(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.delenv("LASTSEEN_ALLOW_PRIVATE_WEBHOOKS", raising=False)

    # Blocked loopback / private / link-local URLs
    for bad in (
        "http://127.0.0.1:8080/hook",
        "http://localhost/hook",
        "http://sub.localhost/hook",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/hook",
        "http://192.168.1.50/hook",
        "http://[::1]/hook",
        "ftp://hooks.example.com/hook",
    ):
        with pytest.raises(DomainError) as exc:
            reminders_module.save_config(data, {"webhook_url": bad})
        assert exc.value.status == 422, bad

    # Explicit opt-in allows private webhooks
    monkeypatch.setenv("LASTSEEN_ALLOW_PRIVATE_WEBHOOKS", "1")
    reminders_module.save_config(data, {"webhook_url": "http://127.0.0.1:9999/dev-hook"})
    monkeypatch.delenv("LASTSEEN_ALLOW_PRIVATE_WEBHOOKS", raising=False)

    # DNS resolution pointing to loopback/private IP is blocked
    def fake_getaddrinfo(_host, _port, type=0):  # noqa: ARG001
        return [(2, 1, 6, "", ("10.20.30.40", 443))]

    monkeypatch.setattr(reminders_module.socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(DomainError) as exc:
        reminders_module.save_config(data, {"webhook_url": "https://rebind.example.test/hook"})
    assert exc.value.status == 422
    monkeypatch.undo()

    # FastAPI lifespan starts and stops ReminderScheduler cleanly without firing on startup
    app = create_app(data_dir=data, web_dist=tmp_path / "no-dist")
    fired = []
    real_dispatch = reminders_module.dispatch_reminders

    def spy_dispatch(*a, **kw):
        fired.append(True)
        return real_dispatch(*a, **kw)

    monkeypatch.setattr(reminders_module, "dispatch_reminders", spy_dispatch)
    reminders_module.save_config(data, {
        "enabled": True,
        "interval_minutes": 60,
        "webhook_url": "https://hooks.example.com/services/SECRET_TOKEN",
        "last_sent_at": iso(now() - timedelta(minutes=5)),
    })

    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Lastseen": "1"}) as client:
        assert app.state.reminder_scheduler._thread is not None
        assert app.state.reminder_scheduler._thread.is_alive()

        # GET /api/reminders/config masks webhook_url and exposes webhook_configured
        get_cfg = client.get("/api/reminders/config")
        assert get_cfg.status_code == 200
        body = get_cfg.json()
        assert body["webhook_configured"] is True
        assert body["webhook_url"] == "https://hooks.example.com/•••"
        assert "SECRET_TOKEN" not in json.dumps(body)

        # PATCH with masked placeholder keeps the original URL intact
        patch_cfg = client.patch(
            "/api/reminders/config",
            json={"webhook_url": "https://hooks.example.com/•••", "min_priority": 2},
        )
        assert patch_cfg.status_code == 200
        assert patch_cfg.json()["min_priority"] == 2
        assert patch_cfg.json()["webhook_url"] == "https://hooks.example.com/•••"
        assert reminders_module.load_config(data)["webhook_url"] == "https://hooks.example.com/services/SECRET_TOKEN"

        # Scheduler did not fire immediately on startup since not due
        assert fired == []

        # POST /api/reminders/dispatch does not leak full webhook_url
        disp = client.post("/api/reminders/dispatch", json={"dry_run": True})
        assert disp.status_code == 200
        assert "SECRET_TOKEN" not in json.dumps(disp.json())
        assert disp.json()["webhook_url"] == "https://hooks.example.com/•••"
        assert disp.json()["webhook_configured"] is True

    # After lifespan exit, scheduler thread stopped cleanly
    assert app.state.reminder_scheduler._thread is None
    app.state.world.store.close()


# ── 6. SAFE_BY & LASTSEEN_API_TOKEN scope ───────────────────────────────────

def test_safe_by_allows_emails_and_unicode_and_rejects_control_chars():
    for good in (
        "Priya",
        "alice@example.com",
        "bob+home@tail123.ts.net",
        "José García",
        "田中",
        "Jean-Luc O_Connor",
    ):
        assert SAFE_BY.fullmatch(good), good

    for bad in (
        "",
        "Alice\nKind: system",
        "Alice\rBob",
        "Alice\x00",
        "a" * 65,
    ):
        assert not SAFE_BY.fullmatch(bad), repr(bad)


def test_api_token_protects_all_non_health_api_routes_on_non_loopback(tmp_path):
    data = tmp_path / "data"
    app = create_app(
        data_dir=data,
        web_dist=tmp_path / "no-dist",
        allowed_hosts=["*.ts.net"],
        api_token="top-secret-token",
    )
    client = TestClient(app, base_url="http://127.0.0.1:8000", headers={"X-Lastseen": "1"})
    try:
        remote = {"Host": "phone.tail999.ts.net"}
        authed = {**remote, "Authorization": "Bearer top-secret-token"}

        # /api/health stays accessible without Bearer token
        assert client.get("/api/health", headers=remote).status_code == 200

        # Non-health GET and POST endpoints on non-loopback require Bearer auth
        for path in ("/api/summary", "/api/items", "/api/reminders/config", "/api/agent/briefing"):
            assert client.get(path, headers=remote).status_code == 401, path
            assert client.get(path, headers=authed).status_code == 200, path

        assert client.post("/api/locations", json={"name": "Den", "kind": "room"}, headers=remote).status_code == 401
        assert client.post("/api/locations", json={"name": "Den", "kind": "room"}, headers=authed).status_code == 201

        # Loopback still works without a Bearer token
        assert client.get("/api/summary").status_code == 200
    finally:
        app.state.world.store.close()
