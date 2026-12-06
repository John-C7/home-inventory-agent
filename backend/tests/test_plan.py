"""Spec 014: the floor plan (2D geometry, heat map, 3D data)."""
import pytest

from .conftest import build_room, git
from lastseen.service import World


def rect(x, y, w, d, h=None, z=None):
    g = {"x": x, "y": y, "w": w, "d": d}
    if h is not None:
        g["h"] = h
    if z is not None:
        g["z"] = z
    return g


@pytest.mark.scenario("SC-014-01")
def test_undrawn_places_get_a_proposed_layout(world):
    ids = build_room(world)
    world.create_location({"name": "Kitchen", "kind": "room"})
    plan = world.plan()
    rooms = {r["name"]: r for r in plan["rooms"]}
    assert all(r["proposed"] for r in rooms.values())
    a, b = rooms["Room 1"]["geometry"], rooms["Kitchen"]["geometry"]
    assert a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"]      # rooms don't overlap
    for zone in rooms["Room 1"]["zones"]:
        g = zone["geometry"]
        assert zone["proposed"]
        assert a["x"] <= g["x"] and g["x"] + g["w"] <= a["x"] + a["w"]
        assert a["y"] <= g["y"] and g["y"] + g["d"] <= a["y"] + a["d"]
    assert plan["unsaved"] == 2 + 2                                        # two rooms, two zones
    assert [v["id"] for v in plan["away"]] == ["elsewhere", ids["bag"]]


@pytest.mark.scenario("SC-014-02")
def test_saving_a_layout_is_one_commit(world):
    ids = build_room(world)
    before = int(git(world, "rev-list", "--count", "HEAD"))
    out = world.save_plan({ids["room"]: rect(0, 0, 4, 3.5), ids["desk"]: rect(0.1, 0.1, 1.4, 0.7, 0.75),
                           ids["night"]: rect(3.3, 1.0, 0.5, 0.45)})
    assert out["changed"] == 3
    assert int(git(world, "rev-list", "--count", "HEAD")) == before + 1
    assert git(world, "log", "-1", "--format=%s").strip() == "plan: Room 1, Desk, Nightstand"
    loc = world.repo.read_yaml("locations.yaml")
    desk = next(l for l in loc if l["id"] == ids["desk"])
    assert desk["geometry"] == {"x": 0.1, "y": 0.1, "w": 1.4, "d": 0.7, "h": 0.75, "z": 0.0}
    room = next(r for r in world.plan()["rooms"] if r["id"] == ids["room"])
    assert room["proposed"] is False
    assert next(z for z in room["zones"] if z["id"] == ids["night"])["geometry"]["h"] == 0.8  # default height
    same = world.save_plan({ids["desk"]: rect(0.1, 0.1, 1.4, 0.7, 0.75)})
    assert (same["changed"], same["commit"], same["warnings"]) == (0, None, [])


@pytest.mark.scenario("SC-014-03")
def test_zones_must_fit_inside_their_room(world):
    ids = build_room(world)
    world.save_plan({ids["room"]: rect(0, 0, 4, 3.5)})
    head = world.repo.head()
    from lastseen.errors import DomainError
    with pytest.raises(DomainError) as err:
        world.save_plan({ids["desk"]: rect(3.5, 0.1, 1.4, 0.7)})
    assert err.value.code == "outside_parent" and err.value.extra["place"] == ids["desk"]
    assert world.repo.head() == head
    # a 5 cm tolerance for hand-drawn edges
    world.save_plan({ids["desk"]: rect(2.64, 0.0, 1.4, 0.7)})


@pytest.mark.scenario("SC-014-04")
def test_draw_the_room_before_the_places_inside_it(world):
    ids = build_room(world)
    from lastseen.errors import DomainError
    with pytest.raises(DomainError) as err:
        world.save_plan({ids["desk"]: rect(0.1, 0.1, 1.4, 0.7)})
    assert err.value.code == "parent_not_on_plan"
    world.save_plan({ids["room"]: rect(0, 0, 4, 3.5), ids["desk"]: rect(0.1, 0.1, 1.4, 0.7)})


@pytest.mark.scenario("SC-014-05")
@pytest.mark.parametrize("geometry,code", [
    ({"x": 0, "y": 0, "w": -1, "d": 2}, "validation_error"),
    ({"x": 0, "y": 0, "w": "wide", "d": 2}, "validation_error"),
    ({"x": 0, "y": 0, "d": 2}, "validation_error"),
    ({"x": 0, "y": 0, "w": 3, "d": 2, "h": 50}, "validation_error"),
])
def test_geometry_is_validated(client, geometry, code):
    res = client.put("/api/plan", json={"places": {"room-1": geometry}})
    assert res.status_code == 422 and res.json()["error"] == code


@pytest.mark.scenario("SC-014-05")
def test_virtual_places_have_no_geometry(client):
    res = client.put("/api/plan", json={"places": {"bag": {"x": 0, "y": 0, "w": 1, "d": 1}}})
    assert res.status_code == 422 and res.json()["error"] == "not_on_plan"


@pytest.mark.scenario("SC-014-06")
def test_heat_map_follows_the_locator(sample: World):
    plan = sample.plan("steve-madden-watch")
    detail = sample.item_detail("steve-madden-watch")
    by_id = {}
    for room in plan["rooms"]:
        by_id[room["id"]] = room
        for zone in room["zones"]:
            by_id[zone["id"]] = zone
            for spot in zone["spots"]:
                by_id[spot["id"]] = spot
    desk_p = sum(l["p"] for l in detail["likely"] if "room-1-desk" in sample.ancestors(l["location"]))
    assert by_id["room-1-desk"]["heat"] == pytest.approx(desk_p, abs=1e-3)
    assert by_id["room-1"]["heat"] >= by_id["room-1-desk"]["heat"]
    total = sum(r["heat"] for r in plan["rooms"]) + sum(a["heat"] for a in plan["away"])
    assert total == pytest.approx(1.0, abs=0.02)
    assert plan["item"]["name"] == "Steve Madden watch"
    assert sample.plan()["item"] is None


@pytest.mark.scenario("SC-014-07")
def test_places_list_the_items_last_seen_there(sample: World):
    plan = sample.plan()
    hall = next(r for r in plan["rooms"] if r["name"] == "Hall")
    entry = next(z for z in hall["zones"] if z["name"] == "Entry table")
    bowl = next(s for s in entry["spots"] if s["name"] == "Key bowl")
    assert "House keys" in bowl["items"]


@pytest.mark.scenario("SC-014-08")
def test_clearing_geometry_and_rebuild(world):
    ids = build_room(world)
    world.save_plan({ids["room"]: rect(0, 0, 4, 3.5), ids["desk"]: rect(0.1, 0.1, 1.4, 0.7)})
    world.save_plan({ids["desk"]: None})
    desk = next(l for l in world.repo.read_yaml("locations.yaml") if l["id"] == ids["desk"])
    assert "geometry" not in desk
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before


@pytest.mark.scenario("SC-014-09")
def test_renaming_keeps_the_geometry(world):
    ids = build_room(world)
    world.save_plan({ids["room"]: rect(0, 0, 4, 3.5)})
    world.update_location(ids["room"], {"name": "Bedroom"})
    room = next(r for r in world.plan()["rooms"] if r["id"] == ids["room"])
    assert room["name"] == "Bedroom" and room["geometry"]["w"] == 4


@pytest.mark.scenario("SC-014-01")
def test_sample_home_has_a_drawn_plan(client):
    plan = client.get("/api/plan?item=house-keys").json()
    assert plan["unsaved"] == 0
    assert {r["name"] for r in plan["rooms"]} == {"Room 1", "Living room", "Kitchen", "Hall", "Bathroom"}
    assert plan["bounds"]["x1"] > 10
