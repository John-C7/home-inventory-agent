"""Spec 030: Find and the answer card tell the truth (place questions, the cutoff, checks and wears as
evidence, pins, recent things, linkable feed rows)."""
from datetime import timedelta

import pytest
import yaml

from lastseen import search
from lastseen.util import iso, now

from .conftest import build_room, git

sc = pytest.mark.scenario


def names(rows) -> set[str]:
    return {r["name"] for r in rows}


def names_ids(rows) -> set[str]:
    return {r["id"] for r in rows}


def ids(result) -> list[str]:
    return [r["item"]["id"] for r in result["results"]]


@sc("SC-030-01")
def test_place_question_returns_a_place_card(client):
    # The scenario's "checked: AirPods Pro not at Bag" after the last sighting there, whatever time it is.
    client.post("/api/sightings", json={"item": "airpods-pro", "location": "bag",
                                        "seen_at": iso(now() - timedelta(hours=1))})
    client.post("/api/checks", json={"item": "airpods-pro", "location": "bag"})

    body = client.get("/api/search", params={"q": "things in the bag"}).json()
    place = body["place"]
    assert place["id"] == "bag" and place["href"] == "#/place/bag" and place["kind"] == "virtual"
    assert place["phrase"] == "In your bag"
    assert {"AirPods Pro", "MacBook charger", "Wallet"} <= names(place["items"])
    assert place["count"] == len(place["items"]) + place["more"]
    assert body["results"] == []
    for row in place["items"]:
        assert row["ago"] and 0 <= row["p_here"] <= 1 and row["location"] == "bag"
    ats = [r["at"] for r in place["items"]]
    assert ats == sorted(ats, reverse=True)                                  # newest first
    airpods = next(r for r in place["items"] if r["name"] == "AirPods Pro")
    assert airpods["checked_not_here_at"]                                    # "checked, not there"
    assert next(r for r in place["items"] if r["name"] == "Wallet")["checked_not_here_at"] is None

    assert client.get("/api/search", params={"q": "what's in the wardrobe"}).json()["place"]["id"] == "room-1-wardrobe"

    # A bare name keeps things at other places with the same word: the TV unit's Shelf is empty, but the
    # things on the top shelves are still answers.
    shelf = client.get("/api/search", params={"q": "shelf"}).json()
    assert shelf["place"]["id"] == "living-room-tv-unit-shelf" and shelf["results"]
    assert all(r["location"]["id"] != "living-room-tv-unit-shelf" for r in shelf["results"])
    assert not {r["item"]["id"] for r in client.get("/api/search", params={"q": "bag"}).json()["results"]} \
        & names_ids(place["items"])

    mixed = client.get("/api/search", params={"q": "chargers in the bag"}).json()
    assert mixed["place"]["id"] == "bag"
    assert mixed["results"] and {r["item"]["category"] for r in mixed["results"]} == {"chargers-cables"}


@sc("SC-030-02")
def test_relative_cutoff_drops_weak_matches(sample, world):
    res = sample.search("where are my keys")
    got = ids(res)
    assert {"house-keys", "car-key-fob"} <= set(got)
    assert "screwdriver-set" not in got
    top = res["results"][0]["score"]
    assert all(r["score"] >= search.SEARCH_RELATIVE_CUTOFF * top for r in res["results"])

    chargers = sample.search("chargers")                                   # SC-004-04 still holds
    assert set(ids(chargers)) == {i["id"] for i in sample.list_items(category="chargers-cables")}
    assert all(r["previous"] == [] for r in chargers["results"][1:])
    assert sample.search("steve madden watch")["results"][0]["previous"]

    room = build_room(world)
    for n in range(12):
        world.create_item({"name": f"Cable {n + 1}", "location": room["shelf"]})
    assert len(world.search("cable")["results"]) == 8                       # the default limit


@sc("SC-030-03")
def test_checked_not_at_reflects_newer_checks_only(client):
    first = client.post("/api/checks", json={"item": "umbrella", "location": "hall-coat-hooks"}).json()
    body = client.get("/api/items/umbrella").json()
    assert [(c["location"], c["phrase"]) for c in body["checked_not_at"]] == [("hall-coat-hooks", "Coat hooks, Hall")]
    assert body["checked_not_at"][0]["at"] == first["check"]["checked_at"]
    hit = client.get("/api/search", params={"q": "umbrella"}).json()["results"][0]
    assert hit["item"]["id"] == "umbrella" and hit["checked_not_at"] == body["checked_not_at"]

    assert client.post(f"/api/commits/{first['commit']}/undo").status_code == 201     # an undone check
    assert client.get("/api/items/umbrella").json()["checked_not_at"] == []

    client.post("/api/checks", json={"item": "umbrella", "location": "hall-coat-hooks",
                                     "checked_at": iso(now() - timedelta(minutes=2))})
    assert len(client.get("/api/items/umbrella").json()["checked_not_at"]) == 1
    client.post("/api/sightings", json={"item": "umbrella", "location": "hall-coat-hooks"})
    assert client.get("/api/items/umbrella").json()["checked_not_at"] == []


@sc("SC-030-04")
def test_lists_agree_with_a_newer_negative_check(client):
    client.post("/api/sightings", json={"item": "airpods-pro", "location": "bag",
                                        "seen_at": iso(now() - timedelta(hours=7))})
    check = client.post("/api/checks", json={"item": "airpods-pro", "location": "bag"}).json()
    body = client.get("/api/lists/leaving-the-house").json()
    row = next(r for r in body["rows"] if r["item"]["id"] == "airpods-pro")
    assert row["at_target"] is False
    assert row["not_found_at_target"] == {"at": check["check"]["checked_at"]}
    assert body["ready"] == sum(r["at_target"] for r in body["rows"])

    client.post("/api/sightings", json={"item": "airpods-pro", "location": "bag"})
    row = next(r for r in client.get("/api/lists/leaving-the-house").json()["rows"] if r["item"]["id"] == "airpods-pro")
    assert row["at_target"] is True and row["not_found_at_target"] is None


@sc("SC-030-04")
def test_a_check_has_to_cover_where_it_was_last_seen(world):
    # Looking in the desk's drawer doesn't rule out its top shelf; looking at the whole desk does.
    room = build_room(world)
    drawer = world.create_location({"name": "Drawer", "kind": "spot", "parent": room["desk"]})["id"]
    t = now()
    cable = world.create_item({"name": "Cable"})["id"]
    world.record_sighting({"item": cable, "location": room["shelf"], "seen_at": iso(t - timedelta(hours=1))})
    lid = world.create_list({"name": "Desk things", "items": [cable], "target": room["desk"]})["id"]
    world.record_check({"item": cable, "location": drawer, "checked_at": iso(t - timedelta(minutes=5))})
    row = world.list_view(lid)["rows"][0]
    assert row["at_target"] is True and row["not_found_at_target"] is None
    card = next(i for i in world.place_answer(room["desk"])["items"] if i["id"] == cable)
    assert card["checked_not_here_at"] is None

    world.record_check({"item": cable, "location": room["desk"], "checked_at": iso(t - timedelta(minutes=1))})
    row = world.list_view(lid)["rows"][0]
    assert row["at_target"] is False and row["not_found_at_target"]["at"]
    assert next(i for i in world.place_answer(room["desk"])["items"] if i["id"] == cable)["checked_not_here_at"]


@sc("SC-030-05")
def test_a_wear_counts_as_touch_evidence_everywhere(world):
    room = build_room(world)
    t = now()
    chinos = world.create_item({"name": "Black chinos", "category": "bottoms"})["id"]
    umbrella = world.create_item({"name": "Umbrella"})["id"]
    watch = world.create_item({"name": "Watch"})["id"]
    world.record_sighting({"item": chinos, "location": room["shelf"], "seen_at": iso(t - timedelta(days=21))})
    world.record_sighting({"item": umbrella, "location": room["shelf"], "seen_at": iso(t - timedelta(days=30))})
    world.record_uses({"items": [watch], "used_at": iso(t - timedelta(days=2))})
    world.record_sighting({"item": watch, "location": room["ntop"], "seen_at": iso(t - timedelta(days=1))})
    worn = world.wear_items({"items": [chinos], "worn_at": iso(t - timedelta(days=1))})

    detail = world.item_detail(chinos)
    assert detail["last_touched"]["kind"] == "worn"
    assert detail["last_touched"]["at"] == worn["uses"][0]["used_at"]
    assert detail["last_touched"]["ago"] == "24 h ago"
    assert world.item_detail(watch)["last_touched"] is None                  # seen after its last use
    assert world.item_detail(umbrella)["last_touched"] is None
    row = next(i for i in world.list_items() if i["id"] == chinos)           # Items shows it too
    assert row["last_touched"]["kind"] == "worn"

    organise = world.organise()
    stale = [i["id"] for i in organise["stale"]]
    assert chinos not in stale and umbrella in stale
    assert world.summary()["stale"] == len(organise["stale"])


@sc("SC-030-06")
def test_pinning_is_a_catalogue_commit(client):
    w = client.app.state.world
    head = git(w, "rev-parse", "HEAD").strip()
    r = client.patch("/api/items/house-keys", json={"pinned": True})
    assert r.status_code == 200 and r.json()["pinned"] is True
    assert git(w, "rev-list", "--count", f"{head}..HEAD").strip() == "1"
    assert git(w, "log", "-1", "--format=%s").strip() == "item: pin House keys"
    sha = git(w, "rev-parse", "HEAD").strip()
    assert w.store.commit(sha)["kind"] == "catalogue"
    assert client.get("/api/commits", params={"limit": 1}).json()["commits"][0]["sentence"] == "You pinned House keys"
    assert [p["id"] for p in client.get("/api/summary").json()["pinned"]] == ["house-keys"]

    keys = list(yaml.safe_load((w.repo.root / "items" / "house-keys.yaml").read_text()))
    assert keys[keys.index("importance") + 1] == "pinned"
    for p in (w.repo.root / "items").glob("*.yaml"):
        if p.name != "house-keys.yaml":
            assert "pinned" not in yaml.safe_load(p.read_text()), p.name

    again = client.patch("/api/items/house-keys", json={"pinned": True}).json()
    assert again["commit"] is None                                           # already pinned: nothing to write
    head = git(w, "rev-parse", "HEAD").strip()
    bad = client.patch("/api/items/house-keys", json={"pinned": "yes"})
    assert bad.status_code == 422 and git(w, "rev-parse", "HEAD").strip() == head

    assert client.patch("/api/items/house-keys", json={"pinned": False}).json()["pinned"] is None
    assert git(w, "log", "-1", "--format=%s").strip() == "item: unpin House keys"
    assert "pinned" not in yaml.safe_load((w.repo.root / "items" / "house-keys.yaml").read_text())
    assert client.get("/api/summary").json()["pinned"] == []

    client.patch("/api/items/wallet", json={"pinned": True})
    client.patch("/api/items/umbrella", json={"name": "Umbrella (big)"})
    client.patch("/api/items/umbrella", json={"pinned": True})
    assert client.get("/api/commits", params={"limit": 1}).json()["commits"][0]["sentence"] == "You pinned Umbrella (big)"
    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-030-07")
def test_recent_items(world):
    room = build_room(world)
    t0 = now() - timedelta(hours=20)
    things = [world.create_item({"name": f"Thing {n}"})["id"] for n in range(10)]
    for n, iid in enumerate(things):
        world.record_sighting({"item": iid, "location": room["shelf"], "seen_at": iso(t0 + timedelta(hours=n))})
    world.record_uses({"items": [things[0]], "used_at": iso(now() - timedelta(minutes=5))})
    world.archive_item(things[9])

    recent = world.summary()["recent_items"]
    assert [r["id"] for r in recent] == [things[0], *reversed(things[2:9])]
    assert len({r["id"] for r in recent}) == len(recent) == 8
    assert recent[0]["touched"] == "used" and recent[0]["ago"] == "5 min ago"
    assert all(r["touched"] == "seen" for r in recent[1:])
    assert recent[1]["location"]["phrase"] == "Top shelf of the desk, Room 1"
    ats = [r["at"] for r in recent]
    assert ats == sorted(ats, reverse=True)


@sc("SC-030-08")
def test_feed_rows_are_linkable_sentences(client):
    w = client.app.state.world
    seen = client.post("/api/sightings", json={"item": "wallet", "location": "bag"}).json()
    event = client.post("/api/routines/gym/run", json={}).json()
    summary = client.get("/api/summary").json()
    rows = {r["sha"]: r for r in summary["recent"]}
    assert rows[seen["commit"]]["href"] == "#/item/wallet"
    assert rows[seen["commit"]]["sentence"] == "You saw Wallet in your bag"
    assert rows[seen["commit"]]["items"] == ["wallet"]
    assert rows[event["commit"]]["href"] == f"#/history?commit={event['commit']}"
    assert rows[event["commit"]]["sentence"].startswith("You went to the gym")
    assert summary["commits"] == int(git(w, "rev-list", "--count", "HEAD").strip())


@sc("SC-030-13")
def test_place_questions_dont_swallow_item_questions(sample):
    entries = sample._place_entries()
    pq = lambda q: search.place_query(q, entries)  # noqa: E731
    for q in ("where are my keys", "plug in adapter", "what's at home", "somewhere else", "elsewhere",
              "home", "bag tag", "steve madden watch", "keys"):
        assert pq(q) is None, q
    desk = pq("desk")
    assert (desk.place, desk.residual, desk.bare) == ("room-1-desk", [], True)
    on_desk = pq("things on the desk")
    assert (on_desk.place, on_desk.residual, on_desk.bare) == ("room-1-desk", [], False)
    bag = pq("chargers in the bag")
    assert (bag.place, bag.residual, bag.bare) == ("bag", ["chargers"], False)
    assert pq("What's in my bag?").place == "bag"
    assert pq("stuff inside the wardrobe").place == "room-1-wardrobe"
    assert pq("on the top shelf of the desk").place == "room-1-desk-top-shelf"


@sc("SC-030-15")
def test_a_thing_matching_only_some_words_is_partial(client):
    body = client.get("/api/search", params={"q": "snorkel kit"}).json()
    assert ids(body) == ["water-bottle"] and body["place"] is None
    assert body["results"][0]["partial"] is True
    for q in ("steve madden watch", "keys"):
        rows = client.get("/api/search", params={"q": q}).json()["results"]
        assert rows and not any(r["partial"] for r in rows), q
