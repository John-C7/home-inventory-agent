"""Spec 018: checklists ("Leaving the house", "Travel") that pack into a place."""
import pytest

from .conftest import build_room, git
from lastseen.errors import DomainError


def setup_list(world):
    ids = build_room(world)
    keys = world.create_item({"name": "House keys"})["id"]
    wallet = world.create_item({"name": "Wallet"})["id"]
    pods = world.create_item({"name": "AirPods"})["id"]
    world.record_sighting({"item": keys, "location": ids["shelf"]})
    world.record_sighting({"item": wallet, "location": ids["bag"]})
    lst = world.create_list({"name": "Leaving the house", "items": [keys, wallet, pods], "target": ids["bag"]})
    return ids, lst, (keys, wallet, pods)


@pytest.mark.scenario("SC-018-01")
def test_creating_a_list_is_a_commit(world):
    ids, lst, _ = setup_list(world)
    assert lst["id"] == "leaving-the-house" and lst["target"] == ids["bag"]
    assert git(world, "log", "-1", "--format=%s").strip() == "list: add Leaving the house (3 items)"
    with pytest.raises(DomainError) as err:
        world.create_list({"name": "Nowhere", "target": "home"})
    assert err.value.code == "too_vague"
    with pytest.raises(DomainError):
        world.create_list({"name": "Ghosts", "items": ["no-such-item"]})


@pytest.mark.scenario("SC-018-02")
def test_rows_show_where_things_are_now(world):
    ids, lst, (keys, wallet, pods) = setup_list(world)
    rows = {r["item"]["id"]: r for r in lst["rows"]}
    assert rows[wallet]["at_target"] is True
    assert rows[keys]["at_target"] is False and rows[keys]["item"]["location"]["id"] == ids["shelf"]
    assert rows[pods]["last_seen"] is None
    assert (lst["ready"], lst["total"]) == (1, 3)


@pytest.mark.scenario("SC-018-03")
def test_packing_is_one_bulk_sighting(world):
    ids, lst, (keys, wallet, pods) = setup_list(world)
    before = int(git(world, "rev-list", "--count", "HEAD"))
    res = world.pack("leaving-the-house", {}, everything=True)
    assert res["count"] == 2                                             # the wallet was already in the bag
    assert int(git(world, "rev-list", "--count", "HEAD")) == before + 1
    assert git(world, "log", "-1", "--format=%s").strip() == "packed: Leaving the house (2 items) → Bag"
    assert res["list"]["ready"] == 3
    assert world.item_detail(keys)["last_seen"]["location"] == ids["bag"]


@pytest.mark.scenario("SC-018-04")
def test_nothing_to_pack_and_no_target(world):
    ids, lst, _ = setup_list(world)
    world.pack("leaving-the-house", {}, everything=True)
    with pytest.raises(DomainError) as err:
        world.pack("leaving-the-house", {}, everything=True)
    assert err.value.code == "nothing_to_pack"
    world.create_list({"name": "Someday", "items": []})
    with pytest.raises(DomainError) as err:
        world.pack("someday", {}, everything=True)
    assert err.value.code == "no_target"


@pytest.mark.scenario("SC-018-05")
def test_edit_delete_and_archived_items(world):
    ids, lst, (keys, wallet, pods) = setup_list(world)
    world.update_list("leaving-the-house", {"items": [keys, pods]})
    world.archive_item(pods)
    view = world.list_view("leaving-the-house")
    assert [r["item"]["id"] for r in view["rows"]] == [keys]
    world.delete_list("leaving-the-house")
    assert world.all_lists() == []
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before


@pytest.mark.scenario("SC-018-03")
def test_lists_api(client):
    lists = client.get("/api/lists").json()
    assert {l["name"] for l in lists} == {"Leaving the house", "Travel"}
    res = client.post("/api/lists/travel/pack", json={"items": ["passport"]})
    assert res.status_code == 201 and res.json()["count"] == 1
    assert client.get("/api/lists/nope").status_code == 404
