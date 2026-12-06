"""Spec 023: click a place on the map and see it. What's there by spot, what's probably there,
and the commits that touched it (its photos went with the photo map, spec 048)."""
import pytest

from lastseen.errors import DomainError
from lastseen.placeview import spot_rank


@pytest.mark.scenario("SC-023-01")
def test_the_desk_shows_its_spots_top_to_bottom_with_their_items(sample):
    v = sample.place_view("room-1-desk")
    assert v["name"] == "Desk" and v["kind"] == "zone" and v["path"] == ["Room 1", "Desk"]
    assert [c["name"] for c in v["children"]] == ["Top shelf", "Desk top", "Drawer 1"]
    there = {i["id"] for c in v["children"] for i in c["items"]} | {i["id"] for i in v["items"]}
    expected = {d["id"] for d in sample.store.items()
                if (d.get("last_seen") or {}).get("location", "").startswith("room-1-desk")}
    assert there == expected and v["count"] == len(expected)
    assert v["geometry"]["w"] > 0 and v["room"]["id"] == "room-1"


def test_spot_order_from_names():
    names = ["Drawer 2", "Bottom", "Desk top", "Top shelf", "Drawer 1", "Hanging rail"]
    assert sorted(names, key=lambda n: spot_rank(n, None)) == ["Top shelf", "Hanging rail", "Desk top",
                                                              "Drawer 1", "Drawer 2", "Bottom"]
    assert spot_rank("Low", {"z": 0.2, "h": 0.1}) > spot_rank("High", {"z": 1.5, "h": 0.1})   # geometry wins


@pytest.mark.scenario("SC-023-02")
def test_probably_here_lists_things_the_locator_still_puts_here(sample):
    v = sample.place_view("room-1-desk")
    inside = {"room-1-desk", *sample._descendants_of("room-1-desk")}
    for it in v["probably"]:
        assert it["p_here"] >= 0.15 and it["last_seen"]["location"] not in inside
    assert v["probably"] == sorted(v["probably"], key=lambda r: -r["p_here"])




@pytest.mark.scenario("SC-023-04")
def test_recent_changes_include_its_spots_and_history_filters_by_place(sample):
    v = sample.place_view("room-1-desk")
    inside = {"room-1-desk", *sample._descendants_of("room-1-desk")}
    assert v["recent"] and all(set(c["places"]) & inside for c in v["recent"])
    page = sample.commits(place="room-1-desk", limit=200)["commits"]
    assert len(page) >= len(v["recent"]) and all(set(c["places"]) & inside for c in page)


@pytest.mark.scenario("SC-023-05")
def test_place_view_api(client):
    res = client.get("/api/places/living-room-sofa/view")
    assert res.status_code == 200 and res.json()["room"]["name"] == "Living room"
    assert client.get("/api/places/nowhere/view").status_code == 404
    assert client.get("/api/places/home/view").json()["error"] == "too_vague"
    room = client.get("/api/places/living-room/view").json()
    assert {c["name"] for c in room["children"]} >= {"Sofa", "TV unit"}
