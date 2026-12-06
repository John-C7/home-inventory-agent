"""Spec 002: the location hierarchy and how places are phrased."""
import pytest

from lastseen.service import DomainError

from .conftest import build_room, git

sc = pytest.mark.scenario


@sc("SC-002-01")
def test_room_to_spot_phrase_and_path(world):
    ids = build_room(world)
    assert ids["shelf"] == "room-1-desk-top-shelf"
    assert world.phrase(ids["shelf"]) == "Top shelf of the desk, Room 1"
    assert world.location_path(ids["shelf"]) == ["Home", "Room 1", "Desk", "Top shelf"]
    assert world.phrase(ids["desk"]) == "Desk, Room 1"
    assert world.phrase(ids["room"]) == "Room 1"


@sc("SC-002-02")
@pytest.mark.parametrize("kind, parent_key", [("spot", "room"), ("zone", "shelf"), ("room", "desk")])
def test_kind_hierarchy_is_enforced(world, kind, parent_key):
    ids = build_room(world)
    with pytest.raises(DomainError) as err:
        world.create_location({"name": "X", "kind": kind, "parent": ids[parent_key]})
    assert (err.value.status, err.value.code) == (422, "invalid_parent")


@sc("SC-002-03")
def test_rename_keeps_id_and_updates_answers(world):
    ids = build_room(world)
    world.create_item({"name": "Steve Madden watch", "category": "watches"})
    world.record_sighting({"item": "steve-madden-watch", "location": ids["shelf"]})
    world.update_location(ids["room"], {"name": "Study"})
    assert git(world, "log", "-1", "--format=%s").strip() == "place: rename Room 1 → Study"
    detail = world.item_detail("steve-madden-watch")
    assert detail["location"]["id"] == "room-1-desk-top-shelf"
    assert detail["location"]["phrase"] == "Top shelf of the desk, Study"


@sc("SC-002-04")
def test_places_in_use_cannot_be_deleted(world):
    ids = build_room(world)
    world.create_item({"name": "Pen", "category": "stationery"})
    world.record_sighting({"item": "pen", "location": ids["shelf"]})
    with pytest.raises(DomainError) as err:
        world.delete_location(ids["desk"])
    assert (err.value.status, err.value.code) == (409, "location_in_use")


@sc("SC-002-05")
def test_tree_counts_include_descendants(world):
    ids = build_room(world)
    for name, loc in [("A", "shelf"), ("B", "shelf"), ("C", "night")]:
        world.create_item({"name": name})
        world.record_sighting({"item": name.lower(), "location": ids[loc]})
    home = world.location_tree()[0]
    room = next(c for c in home["children"] if c["id"] == ids["room"])
    desk = next(c for c in room["children"] if c["id"] == ids["desk"])
    assert (home["item_count"], room["item_count"], desk["item_count"]) == (3, 3, 2)


@sc("SC-002-06")
def test_virtual_places_read_naturally(world):
    ids = build_room(world)
    assert world.phrase(ids["bag"]) == "In your bag"
    office = world.create_location({"name": "Office", "kind": "virtual", "parent": "home"})
    assert world.phrase(office["id"]) == "Office (away)"


@sc("SC-002-07")
def test_search_cost_is_inherited(world):
    room = world.create_location({"name": "Room 1", "kind": "room", "parent": "home"})["id"]
    wardrobe = world.create_location({"name": "Wardrobe", "kind": "zone", "parent": room,
                                      "search_cost_s": 60})["id"]
    shelf = world.create_location({"name": "Top shelf", "kind": "spot", "parent": wardrobe})["id"]
    assert world.search_cost(shelf) == 60
    assert world.search_cost(room) == 20


def test_zone_names_keep_inner_capitals(world):
    room = world.create_location({"name": "Living room", "kind": "room", "parent": "home"})["id"]
    tv = world.create_location({"name": "TV unit", "kind": "zone", "parent": room})["id"]
    drawer = world.create_location({"name": "Left drawer", "kind": "spot", "parent": tv})["id"]
    assert world.phrase(drawer) == "Left drawer of the TV unit, Living room"
