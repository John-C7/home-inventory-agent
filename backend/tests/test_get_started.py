"""Spec 047: Get started. Set up your rooms, furniture, spots and places you go in one go, or explore the sample
home and later start your own without losing it."""
import json
from pathlib import Path

import pytest

from lastseen.errors import DomainError
from lastseen.seed import seed

from .conftest import git

sc = pytest.mark.scenario

SETUP = [
    {"key": "r1", "name": "Bedroom", "kind": "room"},
    {"key": "z1", "name": "Wardrobe", "kind": "zone", "parent": "r1"},
    {"key": "s1", "name": "Top shelf", "kind": "spot", "parent": "z1"},
    {"key": "s2", "name": "Drawer", "kind": "spot", "parent": "z1"},
    {"key": "r2", "name": "Kitchen", "kind": "room"},
    {"key": "z2", "name": "Counter", "kind": "zone", "parent": "r2"},
    {"key": "v1", "name": "Bag", "kind": "virtual", "phrase": "In your bag"},
    {"key": "v2", "name": "Gym", "kind": "virtual", "phrase": "At the gym", "search_cost_s": 3600},
]


@sc("SC-047-01")
def test_a_whole_home_is_set_up_in_one_commit(world):
    before = int(git(world, "rev-list", "--count", "HEAD"))
    out = world.create_places(SETUP)
    assert int(git(world, "rev-list", "--count", "HEAD")) == before + 1
    assert git(world, "log", "-1", "--format=%s") == "place: set up 8 places\n"
    assert len(out["created"]) == 8 and out["existing"] == []
    ids = out["ids"]
    assert world.locations[ids["s1"]]["parent"] == ids["z1"] and world.locations[ids["z1"]]["parent"] == ids["r1"]
    assert world.phrase(ids["s1"]) == "Top shelf of the wardrobe, Bedroom"
    assert world.locations[ids["v2"]]["search_cost_s"] == 3600 and world.phrase(ids["v1"]) == "In your bag"
    row = world.store.commit(out["commit"])
    assert row["kind"] == "plan" and world.sentence(row) == "You set up 8 places"


@sc("SC-047-02")
def test_setting_up_again_reuses_what_exists(world):
    first = world.create_places(SETUP)
    head = world.repo.head()
    again = world.create_places([dict(r, name=r["name"].upper()) for r in SETUP])
    assert again["created"] == [] and again["commit"] is None and world.repo.head() == head
    assert again["ids"] == first["ids"]
    more = world.create_places([{"key": "r", "name": "kitchen", "kind": "room"},
                                {"key": "z", "name": "Fridge", "kind": "zone", "parent": "r"}])
    assert [c["name"] for c in more["created"]] == ["Fridge"]
    assert world.locations[more["ids"]["z"]]["parent"] == first["ids"]["r2"]


@sc("SC-047-03")
def test_a_wrong_row_is_refused_before_anything_is_written(world):
    head = world.repo.head()
    for rows, code in (
        ([{"key": "a", "name": "Desk", "kind": "zone"}], "invalid_parent"),                  # furniture at Home
        ([{"key": "a", "name": "Sam", "kind": "person"}], "validation_error"),               # people come from loans
        ([{"key": "a", "name": "Bedroom", "kind": "room"}, {"key": "b", "name": "Shelf", "kind": "spot",
                                                            "parent": "a"}], "invalid_parent"),
        ([{"key": "a", "name": "", "kind": "room"}], "validation_error"),
        ([{"key": "a", "name": "X", "kind": "room"}, {"key": "a", "name": "Y", "kind": "room"}], "validation_error"),
        ([{"key": "a", "name": "Z", "kind": "zone", "parent": "nowhere"}], "invalid_parent"),
    ):
        with pytest.raises(DomainError) as err:
            world.create_places(rows)
        assert err.value.code == code, rows
    assert world.repo.head() == head


@sc("SC-047-03")
def test_setup_api(empty_client):
    r = empty_client.post("/api/setup/places", json={"places": SETUP})
    assert r.status_code == 201 and len(r.json()["created"]) == 8
    assert empty_client.post("/api/setup/places", json={"places": "nope"}).status_code == 422


@sc("SC-047-04")
def test_the_sample_can_be_left_without_losing_it(world):
    seed(world, rhythm=True)
    assert world.is_sample() and json.loads(world.sample_marker.read_text())["rhythm"] is True
    commits = int(git(world, "rev-list", "--count", "HEAD"))
    out = world.leave_sample()
    kept = world.data_dir / Path(out["set_aside"]).relative_to(world.data_dir) / "world"
    assert kept.is_dir() and int(world.repo.git("-C", str(kept), "rev-list", "--count", "HEAD")) == commits
    assert world.store.items(include_archived=True) == [] and not world.is_sample()
    assert set(world.locations) == {"home", "elsewhere"} and world.summary()["commits"] == 1
    with pytest.raises(DomainError) as err:
        world.leave_sample()
    assert (err.value.status, err.value.code) == (409, "not_sample")


@sc("SC-047-04")
def test_your_own_home_is_never_set_aside(client):
    world = client.app.state.world
    world.sample_marker.unlink(missing_ok=True)
    head = world.repo.head()
    r = client.post("/api/setup/leave-sample")
    assert (r.status_code, r.json()["error"]) == (409, "not_sample")
    assert world.repo.head() == head and client.get("/api/summary").json()["sample"] is False


@sc("SC-047-05")
def test_the_dashboard_sample_has_a_steady_week(empty_client):
    assert empty_client.get("/api/summary").json()["sample"] is False
    assert empty_client.post("/api/admin/seed").status_code == 201
    assert empty_client.get("/api/summary").json()["sample"] is True
    week = empty_client.get("/api/patterns").json()["week"]
    assert {r["activity"] for r in week["Mon"]} == {"Office by car", "Gym"}
    assert [r["activity"] for r in week["Sat"]] == ["Tennis"]
