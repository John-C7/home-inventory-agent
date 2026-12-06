"""Spec 050: Space-efficient git log compaction, storage telemetry, HEAD-keyed query cache, and hot items."""
from pathlib import Path

import pytest

from lastseen import cli
from lastseen.backup import export_archive

from .conftest import build_room

sc = pytest.mark.scenario


@sc("SC-050-01")
def test_git_compaction_reduces_loose_objects_without_changing_head_or_snapshot(world, tmp_path, capsys):
    ids = build_room(world)
    for i in range(6):
        iid = world.create_item({"name": f"Cable {i}", "location": ids["shelf"]})["id"]
        world.record_sighting({"item": iid, "location": ids["bag"]})
        world.record_sighting({"item": iid, "location": ids["ntop"]})

    head_before = world.repo.head()
    snap_before = world.store.snapshot()
    stats_before = world.storage_stats()
    assert stats_before["git"]["loose_objects"] > 0

    res = world.compact_storage()
    assert res["head"] == head_before
    assert res["after"]["loose_objects"] == 0
    assert res["after"]["packs"] >= 1
    assert res["after"]["packed_objects"] >= stats_before["git"]["loose_objects"]
    assert res["after"]["commit_graph"] is True

    # Rebuild from compacted git repo reproduces exact snapshot
    world.rebuild()
    assert world.store.snapshot() == snap_before

    # CLI compact also works cleanly
    world.record_sighting({"item": "cable-0", "location": ids["shelf"]})
    cli.main(["--data", str(world.data_dir), "compact"])
    out = capsys.readouterr().out
    assert "Compacted git history" in out
    assert world.storage_stats()["git"]["loose_objects"] == 0


@sc("SC-050-02")
def test_storage_stats_and_compact_endpoints(empty_client):
    res = empty_client.post("/api/locations", json={"name": "Kitchen", "kind": "room"})
    assert res.status_code == 201
    room = res.json()["id"]
    desk = empty_client.post("/api/locations", json={"name": "Counter", "kind": "zone", "parent": room}).json()["id"]
    empty_client.post("/api/items", json={"name": "Kettle", "location": desk})

    stats = empty_client.get("/api/storage/stats")
    assert stats.status_code == 200
    body = stats.json()
    assert body["items"] == 1
    assert body["commits"] >= 3
    assert body["db_bytes"] > 0
    assert body["git"]["total_objects"] > 0
    assert {"hits", "misses", "hit_rate", "cached_queries", "top_queries"} <= set(body["cache"])

    compact = empty_client.post("/api/storage/compact")
    assert compact.status_code == 200
    cbody = compact.json()
    assert cbody["after"]["loose_objects"] == 0
    assert cbody["after"]["commit_graph"] is True


@sc("SC-050-03")
def test_head_keyed_query_cache_hits_and_invalidates_on_write(world):
    ids = build_room(world)
    keys = world.create_item({"name": "House keys", "location": ids["shelf"]})["id"]

    r1 = world.search("house keys")
    assert r1["results"][0]["location"]["id"] == ids["shelf"]
    hits_after_first = world.cache.hits

    r2 = world.search("house keys")
    assert r2 == r1
    assert world.cache.hits > hits_after_first

    # Writing a new sighting advances HEAD and invalidates the query cache immediately
    world.record_sighting({"item": keys, "location": ids["bag"]})
    misses_before = world.cache.misses
    r3 = world.search("house keys")
    assert world.cache.misses > misses_before
    assert r3["results"][0]["location"]["id"] == ids["bag"]


@sc("SC-050-04")
def test_hot_items_ranks_frequently_used_moved_pinned_and_queried_items(empty_client):
    room = empty_client.post("/api/locations", json={"name": "Hall", "kind": "room"}).json()["id"]
    hook = empty_client.post("/api/locations", json={"name": "Hook", "kind": "zone", "parent": room}).json()["id"]
    bag = empty_client.post("/api/locations", json={"name": "Backpack", "kind": "virtual"}).json()["id"]

    cold = empty_client.post("/api/items", json={"name": "Spare fuse", "location": hook}).json()["id"]
    hot = empty_client.post("/api/items", json={"name": "Daily keys", "location": hook}).json()["id"]
    empty_client.patch(f"/api/items/{hot}", json={"pinned": True})
    empty_client.post("/api/uses", json={"items": [hot]})
    empty_client.post("/api/sightings", json={"item": hot, "location": bag})
    empty_client.get(f"/api/items/{hot}")
    empty_client.get("/api/search?q=daily%20keys")

    res = empty_client.get("/api/items/hot?limit=5")
    assert res.status_code == 200
    rows = res.json()
    assert rows[0]["id"] == hot
    assert rows[0]["hot_score"] > rows[-1]["hot_score"]
    assert "pinned" in rows[0]["reasons"]
    assert rows[0]["location"]["id"] == bag
    assert any(r["id"] == cold for r in rows)


@sc("SC-050-05")
def test_cache_and_storage_reads_never_write_into_data(world, tmp_path):
    ids = build_room(world)
    world.create_item({"name": "Passport", "location": ids["shelf"]})

    # Warm the cache & read stats
    world.search("passport")
    world.search("passport")
    world.hot_items()
    stats = world.storage_stats()
    assert stats["cache"]["hits"] >= 1

    # Snapshot files in data/ before read-only export
    world.store.close()
    before_files = {str(p.relative_to(world.data_dir)): (p.stat().st_size, p.stat().st_mtime_ns)
                    for p in sorted(world.data_dir.rglob("*")) if p.is_file()}
    export_archive(world.data_dir, tmp_path / "backup.tar.gz")
    after_files = {str(p.relative_to(world.data_dir)): (p.stat().st_size, p.stat().st_mtime_ns)
                   for p in sorted(world.data_dir.rglob("*")) if p.is_file()}
    assert after_files == before_files
