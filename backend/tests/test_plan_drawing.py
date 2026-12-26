"""Spec 041: rooms, furniture and spots drawn or taken from a template, in one commit that can be undone (ADR-0022)."""
import pytest

from lastseen.errors import DomainError

from .conftest import git

sc = pytest.mark.scenario

ROOM = {"x": 0.0, "y": 0.0, "w": 4.0, "d": 3.0}
DESK = {"x": 0.0, "y": 0.0, "w": 1.4, "d": 0.7, "h": 0.75}


def shelf(n: int) -> dict:
    return {"x": 0.0, "y": 0.0, "w": 1.4, "d": 0.3, "h": 0.05, "z": round(0.2 * n, 2)}


def desk_rows(room: str, box: dict = DESK, spots: int = 3) -> list[dict]:
    return [{"key": "f", "name": "Study desk", "kind": "zone", "parent": room, "geometry": box},
            *({"key": f"s{n}", "name": f"Shelf {n}", "kind": "spot", "parent": "f",
               "geometry": {**shelf(n), "x": box["x"], "y": box["y"]}} for n in range(1, spots + 1))]


def drawn_room(world, name="Study", box=ROOM) -> str:
    out = world.add_places(name, [{"key": "r", "name": name, "kind": "room", "geometry": box}])
    return out["ids"]["r"]


def count(world) -> int:
    return int(git(world, "rev-list", "--count", "HEAD"))


def subject(world) -> str:
    return git(world, "log", "-1", "--format=%s").strip()


def rebuilds(world) -> None:
    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap


@sc("SC-041-01")
def test_a_template_is_one_commit(world):
    room = drawn_room(world)
    assert subject(world) == "place: add Study"
    before = count(world)
    out = world.add_places("Study desk", desk_rows(room))
    assert count(world) == before + 1
    assert subject(world) == "place: add Study desk with 3 spots"
    assert out["spots"] == 3 and len(out["created"]) == 4 and out["warnings"] == []
    desk = world.locations[out["ids"]["f"]]
    assert desk["geometry"] == {**DESK, "z": 0.0} and desk["parent"] == room
    assert world.locations[out["ids"]["s2"]]["geometry"]["z"] == 0.4
    row = world.commits(limit=1)["commits"][0]
    assert row["kind"] == "plan" and row["undoable"] is True
    assert row["sentence"] == "You added Study desk with 3 spots to the plan"
    rebuilds(world)


@sc("SC-041-01")
def test_the_route(empty_client):
    r = empty_client.post("/api/plan/places", json={
        "label": "Study", "places": [{"key": "r", "name": "Study", "kind": "room", "geometry": ROOM}]})
    assert r.status_code == 201, r.text
    plan = empty_client.get("/api/plan").json()
    assert [x["name"] for x in plan["rooms"]] == ["Study"] and plan["unsaved"] == 0


@sc("SC-041-02")
def test_twice_makes_a_second_one(world):
    room = drawn_room(world)
    first = world.add_places("Study desk", desk_rows(room))
    kept = dict(world.locations[first["ids"]["f"]])
    second = world.add_places("Study desk", desk_rows(room, {**DESK, "x": 2.0}))
    assert world.locations[second["ids"]["f"]]["name"] == "Study desk 2"
    assert world.locations[first["ids"]["f"]] == kept
    third = world.add_places("Study desk", [{"key": "f", "name": "study DESK", "kind": "zone", "parent": room,
                                            "geometry": {**DESK, "y": 2.0}}])
    assert world.locations[third["ids"]["f"]]["name"] == "study DESK 3"
    rebuilds(world)


@sc("SC-041-03")
@pytest.mark.parametrize("label,rows,code", [
    ("Desk", lambda r: desk_rows(r, {**DESK, "w": 9.0}), "outside_parent"),
    ("Desk", lambda r: desk_rows("nowhere"), "invalid_parent"),
    ("Hall", lambda r: [{"key": "r", "name": "Hall", "kind": "room"}], "validation_error"),
    ("Desk", lambda r: [{"key": "f", "name": "Desk", "kind": "zone", "parent": r}], "validation_error"),
    ("  ", lambda r: desk_rows(r), "validation_error"),
    ("Desk", lambda r: [], "validation_error"),
    ("Bag", lambda r: [{"key": "v", "name": "Bag", "kind": "virtual"}], "validation_error"),
    ("Desk", lambda r: [{"key": "f", "name": "Desk", "kind": "zone", "parent": r, "geometry": {**DESK, "x": "left"}}],
     "validation_error"),
])
def test_bad_batches_write_nothing(world, label, rows, code):
    room = drawn_room(world)
    before = count(world)
    with pytest.raises(DomainError) as e:
        world.add_places(label, rows(room))
    assert e.value.status == 422 and e.value.code == code
    assert count(world) == before and len(world.locations) == 3


@sc("SC-041-04")
def test_furniture_in_a_suggested_room_saves_the_room(world):
    room = world.create_location({"name": "Attic", "kind": "room"})["id"]
    before = count(world)
    box = world.plan()["rooms"][0]["geometry"]
    world.add_places("Study desk", desk_rows(room, {**DESK, "x": box["x"], "y": box["y"]}))
    assert count(world) == before + 1
    assert world.locations[room]["geometry"] == box
    rebuilds(world)


@sc("SC-041-05")
def test_an_overlapping_room_warns(world):
    room = drawn_room(world)
    out = world.add_places("Hall", [{"key": "r", "name": "Hall", "kind": "room", "geometry": {**ROOM, "x": 3.0}}])
    (w,) = out["warnings"]
    assert {w["place"], w["overlaps"]} == {out["ids"]["r"], room}


@sc("SC-041-06")
def test_undo_takes_back_exactly_what_it_made(world):
    room = world.create_location({"name": "Attic", "kind": "room"})["id"]
    before = {k: dict(v) for k, v in world.locations.items()}
    box = world.plan()["rooms"][0]["geometry"]
    out = world.add_places("Study desk", desk_rows(room, {**DESK, "x": box["x"], "y": box["y"]}))
    n = count(world)
    done = world.undo_commit(out["commit"])
    assert count(world) == n + 1
    assert subject(world) == "undo place: add Study desk with 3 spots"
    assert {k: dict(v) for k, v in world.locations.items()} == before
    assert done["done"] == "Undone: Study desk is off the plan, with its 3 spots"
    row = world.commits(limit=1)["commits"][0]
    assert row["kind"] == "plan" and row["sentence"] == "You undid: added Study desk with 3 spots"
    with pytest.raises(DomainError) as e:
        world.undo_commit(out["commit"])
    assert e.value.status == 409 and e.value.code == "already_undone"
    rebuilds(world)


@sc("SC-041-06")
def test_undo_keeps_a_room_box_that_is_in_use_now(world):
    room = world.create_location({"name": "Attic", "kind": "room"})["id"]
    box = world.plan()["rooms"][0]["geometry"]
    out = world.add_places("Study desk", desk_rows(room, {**DESK, "x": box["x"], "y": box["y"]}))
    world.add_places("Stool", [{"key": "f", "name": "Stool", "kind": "zone", "parent": room,
                               "geometry": {"x": box["x"] + 2, "y": box["y"] + 2, "w": 0.4, "d": 0.4}}])
    world.undo_commit(out["commit"])
    assert world.locations[room]["geometry"] == box
    assert out["ids"]["f"] not in world.locations
    rebuilds(world)


@sc("SC-041-07")
def test_undo_refuses_while_something_is_there(world):
    room = drawn_room(world)
    out = world.add_places("Study desk", desk_rows(room))
    pen = world.create_item({"name": "Pen", "location": out["ids"]["s1"]})
    before = count(world)
    with pytest.raises(DomainError) as e:
        world.undo_commit(out["commit"])
    assert e.value.status == 409 and e.value.code == "location_in_use"
    assert count(world) == before
    world.record_sighting({"item": pen["id"], "location": room, "source": "placed"})
    world.create_location({"name": "Pencil pot", "kind": "spot", "parent": out["ids"]["f"]})
    with pytest.raises(DomainError) as e:
        world.undo_commit(out["commit"])
    assert "Pencil pot" in e.value.detail
