"""Spec 043: which things are where on the plan, and the lost-and-found layer from finished searches."""
from datetime import timedelta

import pytest

from lastseen.errors import DomainError
from lastseen.lostmode import new_session
from lastseen.util import now

from .conftest import build_room, git

sc = pytest.mark.scenario


def search(world, item: str, looked: list[str], found: str | None, days_ago: float = 0) -> dict:
    """One finished search: "not here" at each place in `looked`, then a find, or giving up."""
    start = now() - timedelta(days=days_ago, minutes=30)
    session = new_session(start)
    for n, lid in enumerate(looked, 1):
        world.lost_stop(item, {"session": session, "location": lid, "result": "not_here"}, start + timedelta(minutes=n))
    end = start + timedelta(minutes=len(looked) + 1)
    if found:
        return world.lost_stop(item, {"session": session, "location": found, "result": "found"}, end)
    return world.lost_end(item, {"session": session}, end)


@pytest.fixture
def home(world):
    at = build_room(world)
    at["keys"] = world.create_item({"name": "House keys", "location": at["shelf"]})["id"]
    at["wallet"] = world.create_item({"name": "Wallet", "location": at["night"]})["id"]
    return world, at


def by_id(world, **kw) -> dict:
    return {p["id"]: p for p in world.lost_places(**kw)["places"]}


@sc("SC-043-01")
def test_the_plan_says_which_things_are_where(home):
    world, at = home
    (room,) = world.plan()["rooms"]
    desk = next(z for z in room["zones"] if z["id"] == at["desk"])
    shelf = next(s for s in desk["spots"] if s["id"] == at["shelf"])
    assert shelf["things"] == [{"id": at["keys"], "name": "House keys"}] and shelf["items"] == ["House keys"]
    assert desk["things"] == [] and room["things"] == []


@sc("SC-043-02")
def test_a_drop_is_an_undoable_move(home):
    world, at = home
    before = int(git(world, "rev-list", "--count", "HEAD"))
    out = world.record_sighting({"item": at["keys"], "location": at["night"], "source": "placed"})
    assert int(git(world, "rev-list", "--count", "HEAD")) == before + 1
    assert git(world, "log", "-1", "--format=%s").startswith("placed: House keys @ ")
    where = lambda: world.store.item(at["keys"])["last_seen"]["location"]  # noqa: E731
    assert where() == at["night"]
    world.undo_commit(out["commit"])
    assert where() == at["shelf"]


@sc("SC-043-03")
def test_finds_and_misses_per_place(home):
    world, at = home
    search(world, at["keys"], [at["shelf"], at["night"]], at["desk"])
    search(world, at["wallet"], [at["shelf"]], None)
    out = world.lost_places()
    assert (out["searches"], out["found"], out["gave_up"], out["enough"], out["unplaced"]) == (2, 1, 1, False, 0)
    places = {p["id"]: p for p in out["places"]}
    assert (places[at["desk"]]["found"], places[at["desk"]]["missed"]) == (1, 0)
    assert (places[at["shelf"]]["found"], places[at["shelf"]]["missed"]) == (0, 2)
    assert places[at["shelf"]]["room"] == at["room"]
    assert {(i["name"], i["missed"]) for i in places[at["shelf"]]["items"]} == {("House keys", 1), ("Wallet", 1)}
    assert at["bag"] not in places


@sc("SC-043-04")
def test_undone_searches_dont_count(home):
    world, at = home
    out = search(world, at["keys"], [at["shelf"]], at["desk"])
    world.undo_commit(out["commit"])
    assert world.lost_places()["places"] == [] and world.lost_places()["searches"] == 0


@sc("SC-043-05")
def test_only_the_days_you_asked_for(home):
    world, at = home
    search(world, at["keys"], [], at["desk"], days_ago=300)
    search(world, at["keys"], [], at["night"], days_ago=5)
    assert set(by_id(world, days=30)) == {at["night"]}
    assert set(by_id(world)) == {at["night"], at["desk"]}
    for bad in (0, -1, 5000):
        with pytest.raises(DomainError) as e:
            world.lost_places(days=bad)
        assert e.value.status == 422


@sc("SC-043-05")
def test_the_route_reads_only(client):
    head = client.app.state.world.repo.head()
    assert client.get("/api/plan/lost", params={"days": 90}).status_code == 200
    assert client.get("/api/plan/lost", params={"days": "soon"}).status_code == 422
    assert client.app.state.world.repo.head() == head


@sc("SC-043-06")
def test_a_deleted_place_is_left_out_and_said(home):
    world, at = home
    search(world, at["keys"], [at["ntop"]], at["desk"])
    world.delete_location(at["ntop"])
    out = world.lost_places()
    assert [p["id"] for p in out["places"]] == [at["desk"]] and out["unplaced"] == 1 and out["searches"] == 1
