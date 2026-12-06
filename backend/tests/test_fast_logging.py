"""Spec 029: fast logging and editing (create an item already placed, recent places, quick-log choices)."""
import json
from datetime import datetime, timedelta

import pytest

from .conftest import git

sc = pytest.mark.scenario


def head(client) -> str:
    return client.get("/api/health").json()["head"]


def house_keys_seen_last(client) -> None:
    """"keys" ties House keys and Car key fob, and the newer sighting wins. The sample's House keys sighting is at
    07:50 today, which the seed skips before 07:50, so say it was seen a minute ago instead of trusting the clock."""
    at = (datetime.now().astimezone() - timedelta(minutes=1)).replace(microsecond=0).isoformat()
    r = client.post("/api/sightings", json={"item": "house-keys", "location": "hall-entry-table-key-bowl", "seen_at": at})
    assert r.status_code == 201, r.text


@sc("SC-029-01")
def test_create_an_item_already_placed_in_one_commit(client):
    before = head(client)
    res = client.post("/api/items", json={"name": "Bike lock", "location": "kitchen-counter"})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["id"] == "bike-lock" and body["location"]["id"] == "kitchen-counter"
    assert body["commit"] == head(client)
    world = client.app.state.world
    assert git(world, "rev-list", "--count", f"{before}..HEAD").strip() == "1"
    assert git(world, "log", "-1", "--format=%s").strip() == "item: add Bike lock @ Kitchen / Counter"
    assert "Kind: catalogue" in git(world, "log", "-1", "--format=%B")
    files = git(world, "show", "--name-only", "--format=", "HEAD").split()
    assert "items/bike-lock.yaml" in files and any(f.startswith("sightings/") for f in files)
    added = [l for l in git(world, "show", "--format=", "HEAD", "--", "sightings").splitlines()
             if l.startswith("+{")]
    assert len(added) == 1 and json.loads(added[0][1:])["item"] == "bike-lock"
    detail = client.get("/api/items/bike-lock").json()
    assert detail["last_seen"]["location"] == "kitchen-counter" and detail["status"] == "seen"
    assert detail["location"]["phrase"] == "Counter, Kitchen"
    hits = client.get("/api/search", params={"q": "bike lock"}).json()["results"]
    assert hits[0]["item"]["id"] == "bike-lock" and hits[0]["location"]["id"] == "kitchen-counter"
    row = client.get(f"/api/commits/{body['commit']}").json()
    assert row["sentence"] == "You added Bike lock at the counter, Kitchen"
    # an add is a catalogue change; since spec 035 History can undo it for a day (its thing is archived)
    assert row["kind"] == "catalogue" and row["undoable"]
    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap


@sc("SC-029-01")
def test_create_without_a_place_is_unchanged(world):
    item = world.create_item({"name": "Bike lock"})
    assert item["last_seen"] is None and item["status"] == "never_seen"
    assert git(world, "log", "-1", "--format=%s").strip() == "item: add Bike lock"


@sc("SC-029-01")
def test_a_name_with_an_at_sign_is_still_a_name(client):
    plain = client.post("/api/items", json={"name": "Cable @ desk"}).json()
    assert client.get(f"/api/commits/{plain['commit']}").json()["sentence"] == "You added Cable @ desk"
    placed = client.post("/api/items", json={"name": "Lamp @ home", "location": "kitchen-counter"}).json()
    assert client.get(f"/api/commits/{placed['commit']}").json()["sentence"] == \
        "You added Lamp @ home at the counter, Kitchen"


@sc("SC-029-01")
def test_create_with_a_place_and_a_time(client):
    res = client.post("/api/items", json={"name": "Bike lock", "location": "kitchen-counter",
                                          "seen_at": "2026-01-02T08:00:00+00:00"})
    assert res.status_code == 201
    assert res.json()["last_seen"]["at"].startswith("2026-01-02")
    future = client.post("/api/items", json={"name": "Bike lock", "location": "kitchen-counter",
                                             "seen_at": "2999-01-01T00:00:00+00:00"})
    assert future.status_code == 422


@sc("SC-029-02")
@pytest.mark.parametrize("location, status, code", [("home", 422, "too_vague"), ("nowhere", 404, "not_found")])
def test_create_with_a_vague_place_writes_nothing(client, location, status, code):
    before = head(client)
    res = client.post("/api/items", json={"name": "Bike lock", "location": location})
    assert (res.status_code, res.json()["error"]) == (status, code)
    assert head(client) == before
    world = client.app.state.world
    assert not (world.repo.root / "items/bike-lock.yaml").exists()
    assert client.get("/api/items/bike-lock").status_code == 404


@sc("SC-029-03")
def test_recent_places(world):
    world.create_location({"name": "Hall", "kind": "room"})
    world.create_location({"name": "Kitchen", "kind": "room"})
    world.create_location({"name": "Counter", "kind": "zone", "parent": "kitchen"})
    world.create_location({"name": "Desk", "kind": "room"})
    world.create_location({"name": "Shed", "kind": "room"})
    a = world.create_item({"name": "Keys"})["id"]
    b = world.create_item({"name": "Wallet"})["id"]
    seen = lambda item, place: world.record_sighting({"item": item, "location": place})["commit"]  # noqa: E731
    seen(a, "shed")
    seen(a, "hall")
    seen(b, "kitchen-counter")
    seen(a, "hall")
    desk = seen(a, "desk")
    world.undo_commit(desk)
    world.delete_location("shed")
    recent = world.recent_locations(6)
    assert [r["id"] for r in recent] == ["hall", "kitchen-counter"]
    assert recent[1]["phrase"] == "Counter, Kitchen" and recent[0]["at"]
    assert [r["id"] for r in world.recent_locations(1)] == ["hall"]


@sc("SC-029-03")
def test_recent_places_api(client):
    client.post("/api/sightings", json={"item": "umbrella", "location": "kitchen-counter"})
    res = client.get("/api/locations/recent", params={"limit": 6})
    assert res.status_code == 200
    rows = res.json()
    assert rows[0]["id"] == "kitchen-counter" and len(rows) <= 6
    assert len({r["id"] for r in rows}) == len(rows) and "home" not in {r["id"] for r in rows}
    assert {"id", "phrase", "path", "kind", "at"} <= set(rows[0])
    assert len(client.get("/api/locations/recent", params={"limit": 500}).json()) <= 20


@sc("SC-029-04")
def test_quick_choices_override_the_fuzzy_match(client):
    house_keys_seen_last(client)
    text = "keys in the key bowl"
    preview = client.post("/api/quick", json={"text": text}).json()
    row = preview["items"][0]
    assert row["match"]["id"] == "house-keys" and row["alternatives"][0]["id"] == "car-key-fob"
    assert row["match"]["category"] and row["alternatives"][0]["category"]
    res = client.post("/api/quick", json={"text": text, "apply": True, "choices": {"keys": "car-key-fob"}})
    assert res.status_code == 200, res.text
    assert res.json()["item_ids"] == ["car-key-fob"]
    assert res.json()["done"] == "Car key fob → Key bowl of the entry table, Hall"
    world = client.app.state.world
    assert world.item_detail("car-key-fob")["last_seen"]["location"] == "hall-entry-table-key-bowl"


@sc("SC-029-04")
def test_quick_choice_of_both(client):
    before = head(client)
    res = client.post("/api/quick", json={"text": "keys in the key bowl", "apply": True,
                                          "choices": {"keys": ["house-keys", "car-key-fob"]}})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["item_ids"] == ["house-keys", "car-key-fob"]
    assert [a["id"] for a in body["items"][0]["also"]] == ["car-key-fob"]
    world = client.app.state.world
    assert git(world, "rev-list", "--count", f"{before}..HEAD").strip() == "1"
    for iid in ("house-keys", "car-key-fob"):
        assert world.item_detail(iid)["last_seen"]["location"] == "hall-entry-table-key-bowl"


@sc("SC-029-04")
@pytest.mark.parametrize("choice", ["nope", ["house-keys", "nope"]])
def test_quick_choice_of_an_unknown_item_is_refused(client, choice):
    before = head(client)
    res = client.post("/api/quick", json={"text": "keys in the key bowl", "apply": True, "choices": {"keys": choice}})
    assert (res.status_code, res.json()["error"]) == (422, "unknown_item")
    assert head(client) == before


@sc("SC-029-04")
def test_quick_choice_for_another_chunk_is_ignored(client):
    house_keys_seen_last(client)
    res = client.post("/api/quick", json={"text": "keys in the key bowl", "choices": {"wallet": "passport"}}).json()
    assert res["item_ids"] == ["house-keys"]


@sc("SC-029-05")
def test_repeat_use_is_flagged_in_the_preview(world):
    world.create_item({"name": "Steve Madden watch"})
    assert world.quick("used watch")["items"][0]["used_today"] == 0
    world.quick("used watch", apply=True)
    before = world.repo.head()
    preview = world.quick("used watch")
    assert preview["items"][0]["match"]["id"] == "steve-madden-watch"
    assert preview["items"][0]["used_today"] == 1
    assert world.repo.head() == before                      # a preview writes nothing
    again = world.quick("used watch", apply=True)          # an undone use doesn't count
    world.undo_commit(again["commit"])
    assert world.quick("used watch")["items"][0]["used_today"] == 1
    assert "used_today" not in world.quick("washed watch")["items"][0]


@sc("SC-029-06")
def test_done_strings_are_past_tense(client):
    used = client.post("/api/quick", json={"text": "used watch and airpods", "apply": True}).json()
    assert used["done"] == "Used today: Steve Madden watch, AirPods Pro"
    house_keys_seen_last(client)
    seen = client.post("/api/quick", json={"text": "keys in the key bowl", "apply": True}).json()
    assert seen["done"] == "House keys → Key bowl of the entry table, Hall"
    washed = client.post("/api/quick", json={"text": "washed jeans", "apply": True}).json()
    assert washed["done"] == "Washed Blue jeans"
    wore = client.post("/api/quick", json={"text": "wore office blue", "apply": True}).json()
    assert wore["done"] == "Wore Office blue"
    gym = client.post("/api/quick", json={"text": "going to the gym", "apply": True}).json()
    assert gym["done"].startswith("Gym: ") and ("moved" in gym["done"] or "already there" in gym["done"])
    back = client.post("/api/quick", json={"text": "back from the gym", "apply": True}).json()
    assert back["done"].startswith("Back from ")
    preview = client.post("/api/quick", json={"text": "used watch"}).json()
    assert "done" not in preview or preview["done"] is None


@sc("SC-029-01")
def test_search_results_say_whether_it_is_a_garment(client):
    hits = client.get("/api/search", params={"q": "white tee"}).json()["results"]
    assert hits[0]["item"]["garment"] is True
    hits = client.get("/api/search", params={"q": "passport"}).json()["results"]
    assert hits[0]["item"]["garment"] is False
