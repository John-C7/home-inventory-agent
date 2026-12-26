"""Spec 048: the 3D view and the photo map are retired; the 2D plan stays as it was.

A world written by an older lastseen can still hold `scans/<room>.yaml` and `scan:` commits. Those stay in
its history (nothing is rewritten), but nothing reads them any more: the plan, the place view and
deleting a place ignore them, and a rebuild still equals the projection."""
import pytest

from lastseen.store import SCHEMA_VERSION

from .conftest import git

sc = pytest.mark.scenario


def _old_scan(world, room: str) -> str:
    """What the retired photo map wrote: one room's photos and where each was taken, as one commit."""
    doc = {"room": room, "shots": [{"id": "sh_1", "photo": "a" * 64, "width": 64, "height": 48, "f35": None,
                                    "added_at": "2026-09-01T10:00:00+00:00",
                                    "pose": {"x": 1.0, "y": 1.0, "heading_deg": 90, "height_m": 1.4}}]}
    with world.saving(), world.repo.transaction(f"scan: add 1 photo of {world.locations[room]['name']}") as tx:
        tx.write_yaml(f"scans/{room}.yaml", doc)
    return tx.sha


@sc("SC-048-01")
def test_an_older_world_with_photo_map_data_opens_and_rebuilds(world):
    study = world.create_location({"name": "Study", "kind": "room"})["id"]
    sha = _old_scan(world, study)
    world.rebuild()
    before = world.store.snapshot()
    assert "scans" not in before and int(SCHEMA_VERSION) >= 8       # 8 dropped scans; 049 made it 9
    world.rebuild()
    assert world.store.snapshot() == before
    # its history still reads as a sentence, and the file is still in git
    row = world.store.commit(sha)
    assert row["kind"] == "scan" and world.sentence(row) == "You added 1 photo of Study"
    assert "shots:" in git(world, "show", f"HEAD:scans/{study}.yaml")


@sc("SC-048-02")
def test_the_plan_and_the_place_view_carry_no_photo_data(sample):
    room = sample.plan()["rooms"][0]
    assert "shots" not in room and "map" not in room
    view = sample.place_view("room-1-desk")
    assert "photos" not in view and "topdown" not in view
    saved = sample.save_plan({"room-1": room["geometry"] | {"x": room["geometry"]["x"] + 0.05}})
    assert set(saved) == {"changed", "commit", "warnings"}


@sc("SC-048-02")
def test_the_photo_map_endpoints_are_gone(client):
    for path in ("/api/map/status", "/api/map/rooms/room-1", "/api/map/rooms/room-1/topdown.png",
                 "/api/map/rooms/room-1/points.bin"):
        assert client.get(path).status_code == 404, path
    assert client.post("/api/map/rooms/room-1/build").status_code in (404, 405)
    assert client.get("/api/plan").status_code == 200


@sc("SC-048-03")
def test_photos_no_longer_hold_a_place_or_move_with_a_room(world):
    study = world.create_location({"name": "Study", "kind": "room"})["id"]
    _old_scan(world, study)
    box = world.plan()["rooms"][0]["geometry"]
    world.save_plan({study: box | {"x": box["x"] + 3}})
    assert git(world, "show", "--name-only", "--format=", "HEAD").split() == ["locations.yaml"]
    assert "photos" not in world.location_uses(study)
    world.delete_location(study)                                         # old photos don't block it
    assert study not in world.locations
