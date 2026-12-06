"""Spec 031: the map and your places on a phone. Moving furniture to another room, confirming everything
in a place at once, and the place view's preposition and crumbs."""
from datetime import timedelta

import pytest

from .conftest import git
from lastseen.placeview import preposition
from lastseen.plan import carry_box
from lastseen.util import now, parse_dt

sc = pytest.mark.scenario

SHELF_BOX = {"x": 0.2, "y": 0.15, "w": 1.2, "d": 0.3, "h": 0.05, "z": 0.75}


def head(world) -> str:
    return git(world, "rev-parse", "HEAD").strip()


def count(world) -> int:
    return int(git(world, "rev-list", "--count", "HEAD"))


def last_commit(client) -> dict:
    return client.get("/api/commits", params={"limit": 1}).json()["commits"][0]


def add_room(client, name: str, box: dict) -> str:
    rid = client.post("/api/locations", json={"name": name, "kind": "room", "parent": "home"}).json()["id"]
    assert client.put("/api/plan", json={"places": {rid: box}}).status_code == 200
    return rid


@sc("SC-031-01")
def test_move_a_zone_to_another_room(client):
    w = client.app.state.world
    assert client.put("/api/plan", json={"places": {"room-1-desk-top-shelf": SHELF_BOX}}).status_code == 200
    study = add_room(client, "Study", {"x": 12.0, "y": 0.0, "w": 3.0, "d": 3.0})
    on_desk = sorted(d["id"] for d in w.store.items_last_seen_in({"room-1-desk", *w._descendants_of("room-1-desk")}))
    spots = sorted(l["id"] for l in w.locations.values() if l.get("parent") == "room-1-desk")
    before = count(w)

    r = client.patch("/api/locations/room-1-desk", json={"parent": study})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["parent"] == study and body["warnings"] == [] and body["commit"]
    assert count(w) == before + 1
    assert git(w, "log", "-1", "--format=%s").strip() == "place: move Desk → Study"
    row = last_commit(client)
    assert row["kind"] == "plan" and row["sentence"] == "You moved the place Desk to Study"

    desk = w.locations["room-1-desk"]
    assert desk["parent"] == study
    assert desk["geometry"] == {"x": 12.1, "y": 0.1, "w": 1.4, "d": 0.7, "h": 0.75, "z": 0.0}   # same offset in the room
    assert w.locations["room-1-desk-top-shelf"]["geometry"] == {**SHELF_BOX, "x": 12.2}          # the spot came along
    assert sorted(l["id"] for l in w.locations.values() if l.get("parent") == "room-1-desk") == spots
    assert sorted(d["id"] for d in w.store.items_last_seen_in({"room-1-desk", *w._descendants_of("room-1-desk")})) == on_desk
    assert w.phrase("room-1-desk-top-shelf") == "Top shelf of the desk, Study"
    plan = client.get("/api/plan").json()
    assert "room-1-desk" in {z["id"] for r_ in plan["rooms"] if r_["id"] == study for z in r_["zones"]}

    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-031-01")
def test_a_zone_that_doesnt_fit_loses_its_box_with_a_warning(client):
    w = client.app.state.world
    client.put("/api/plan", json={"places": {"room-1-desk-top-shelf": SHELF_BOX}})
    closet = add_room(client, "Closet", {"x": 12.0, "y": 4.0, "w": 1.0, "d": 1.0})
    r = client.patch("/api/locations/room-1-desk", json={"parent": closet})
    assert r.status_code == 200, r.text
    (warning,) = r.json()["warnings"]
    assert warning["place"] == "room-1-desk" and warning["reason"] == "geometry_cleared"
    assert "Closet" in warning["detail"]
    assert "geometry" not in w.locations["room-1-desk"]
    assert "geometry" not in w.locations["room-1-desk-top-shelf"]      # nothing left pointing at Room 1

    # into a room that isn't drawn yet: also off the plan until it's drawn
    attic = client.post("/api/locations", json={"name": "Attic", "kind": "room"}).json()["id"]
    r = client.patch("/api/locations/room-1-nightstand", json={"parent": attic})
    assert r.status_code == 200 and r.json()["warnings"][0]["reason"] == "geometry_cleared"
    assert client.get("/api/plan").status_code == 200

    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-031-01")
def test_a_spot_drawn_on_undrawn_furniture_comes_off_the_plan_with_the_right_reason(client):
    w = client.app.state.world
    unit = client.post("/api/locations", json={"name": "Shelf unit", "kind": "zone", "parent": "room-1"}).json()["id"]
    tray = client.post("/api/locations", json={"name": "Tray", "kind": "spot", "parent": unit}).json()["id"]
    assert client.put("/api/plan", json={"places": {tray: {"x": 0.5, "y": 0.5, "w": 0.3, "d": 0.2, "h": 0.05,
                                                            "z": 0.4}}}).status_code == 200
    r = client.patch(f"/api/locations/{tray}", json={"parent": "room-1-desk"})
    assert r.status_code == 200, r.text
    (warning,) = r.json()["warnings"]
    assert warning["reason"] == "geometry_cleared" and "bigger" not in warning["detail"]
    assert "Desk" in warning["detail"] and "geometry" not in w.locations[tray]
    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


def test_carry_box_keeps_the_offset_and_pulls_inside():
    old = {"x": 0, "y": 0, "w": 4, "d": 4, "h": 2.5, "z": 0}
    new = {"x": 10, "y": 2, "w": 2, "d": 3, "h": 2.5, "z": 0}
    box = {"x": 1.5, "y": 0.5, "w": 1, "d": 0.5, "h": 0.8, "z": 0}
    moved = carry_box(box, old, new)
    assert moved == {"x": 11.0, "y": 2.5, "w": 1, "d": 0.5, "h": 0.8, "z": 0}     # pulled back inside on x
    assert carry_box({**box, "w": 2.5}, old, new) is None                           # wider than the room
    assert carry_box(box, None, new) is None and carry_box(box, old, None) is None


@sc("SC-031-02")
@pytest.mark.parametrize("lid, body, status, code", [
    ("room-1-desk-drawer-1", {"parent": "room-1"}, 422, "invalid_parent"),     # a spot under a room
    ("room-1", {"parent": "room-1-desk"}, 422, "invalid_parent"),             # a room under its own furniture
    ("room-1-desk", {"parent": "room-1-desk"}, 422, "invalid_parent"),        # into itself
    ("room-1-desk", {"parent": None}, 422, "invalid_parent"),
    ("room-1-desk", {"parent": "nowhere"}, 404, "not_found"),
    ("bag", {"parent": "room-1"}, 422, "invalid_parent"),                     # away places stay at Home
    ("elsewhere", {"parent": "home"}, 409, "protected"),
])
def test_invalid_moves_are_refused(client, lid, body, status, code):
    w = client.app.state.world
    before = head(w)
    r = client.patch(f"/api/locations/{lid}", json=body)
    assert r.status_code == status, r.text
    assert r.json()["error"] == code and r.json()["detail"]
    assert head(w) == before


def wardrobe_items(w, spot: str | None = None) -> list[str]:
    root = spot or "room-1-wardrobe"
    return sorted(d["id"] for d in w.store.items_last_seen_in({root, *w._descendants_of(root)}))


@sc("SC-031-03")
def test_confirm_everything_in_a_place(client):
    w = client.app.state.world
    ids = wardrobe_items(w)
    assert len(ids) >= 5
    before = {i: w.store.item(i)["last_seen"] for i in ids}
    keys_before = w.store.item("house-keys")["last_seen"]
    n = count(w)

    r = client.post("/api/places/room-1-wardrobe/confirm", json={})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["count"] == len(ids) and sorted(out["items"]) == ids and out["commit"]
    assert count(w) == n + 1
    assert git(w, "log", "-1", "--format=%s").strip() == f"seen: {len(ids)} items @ Wardrobe"
    row = last_commit(client)
    assert row["kind"] == "move" and row["sentence"] == f"You saw {len(ids)} things still at the wardrobe, Room 1"
    t = now()
    for i in ids:
        last = w.store.item(i)["last_seen"]
        assert last["location"] == before[i]["location"]                   # each at its own spot
        assert last["sighting"] != before[i]["sighting"]
        assert abs(parse_dt(last["at"]) - t) < timedelta(minutes=1)
    assert w.store.item("house-keys")["last_seen"] == keys_before

    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap

    undo = client.post(f"/api/commits/{out['commit']}/undo")
    assert undo.status_code == 201, undo.text
    assert {i: w.store.item(i)["last_seen"] for i in ids} == before


@sc("SC-031-04")
def test_confirm_one_spot_and_refuse_outsiders(client):
    w = client.app.state.world
    shelf = wardrobe_items(w, "room-1-wardrobe-top-shelf")
    rail = wardrobe_items(w, "room-1-wardrobe-hanging-rail")
    rail_before = {i: w.store.item(i)["last_seen"] for i in rail}
    r = client.post("/api/places/room-1-wardrobe/confirm", json={"spot": "room-1-wardrobe-top-shelf"})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["items"]) == shelf
    assert {i: w.store.item(i)["last_seen"] for i in rail} == rail_before

    one = client.post("/api/places/room-1-wardrobe/confirm", json={"items": [rail[0]]})
    assert one.status_code == 200 and one.json()["count"] == 1
    assert git(w, "log", "-1", "--format=%s").strip().startswith(f"seen: {w.store.item(rail[0])['name']} @ ")

    before = head(w)
    for path, body, status, code in [
        ("room-1-wardrobe", {"items": ["house-keys"]}, 422, "not_here"),
        ("room-1-wardrobe", {"items": [rail[0], "house-keys"]}, 422, "not_here"),
        ("room-1-wardrobe", {"spot": "hall-entry-table-key-bowl"}, 422, "validation_error"),
        ("room-1-wardrobe", {"items": ["no-such-thing"]}, 404, "not_found"),
        ("home", {}, 422, "too_vague"),
        ("office", {}, 422, "nothing_here"),
        ("nowhere", {}, 404, "not_found"),
    ]:
        r = client.post(f"/api/places/{path}/confirm", json=body)
        assert (r.status_code, r.json()["error"]) == (status, code), (path, body, r.text)
        assert r.json()["detail"]
    assert "House keys" in client.post("/api/places/room-1-wardrobe/confirm", json={"items": ["house-keys"]}).json()["detail"]
    assert head(w) == before


@sc("SC-031-05")
def test_place_view_preposition_and_crumbs(client):
    bag = client.get("/api/places/bag/view").json()
    assert bag["preposition"] == "in" and [c["id"] for c in bag["crumbs"]] == ["home", "bag"]
    desk = client.get("/api/places/room-1-desk/view").json()
    assert desk["preposition"] == "on"
    assert [c["id"] for c in desk["crumbs"]] == ["home", "room-1", "room-1-desk"]
    assert [c["name"] for c in desk["crumbs"]][1:] == ["Room 1", "Desk"]
    for lid, prep in [("room-1-wardrobe", "in"), ("room-1-desk-drawer-1", "in"), ("room-1-desk-top-shelf", "on"),
                      ("room-1", "in"), ("bathroom-cabinet", "in"), ("hall-coat-hooks", "on")]:
        assert client.get(f"/api/places/{lid}/view").json()["preposition"] == prep, lid


def test_preposition_words():
    assert preposition("virtual", "Office") == "in"
    assert preposition("room", "Hall") == "in"
    assert preposition("zone", "Kitchen cupboard") == "in"
    assert preposition("zone", "Toolbox") == "in"
    assert preposition("spot", "Drawer 2") == "in"
    assert preposition("zone", "Desk") == "on"
    assert preposition("zone", "Bookcase") == "on"          # "case" only as a word of its own
    assert preposition("spot", "Pencil case") == "in"
