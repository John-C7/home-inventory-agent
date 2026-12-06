"""Spec 028: undo every everyday write with append-only retractions, and a History that reads like a diary."""
import json
from datetime import timedelta

import pytest

from .conftest import git
from lastseen.errors import DomainError
from lastseen.util import now, parse_dt
from lastseen.worldrepo import split_message


def home(world) -> dict:
    """Hall › Entry table › Key bowl, Hall › Coat hooks, Kitchen › Counter, and the Bag, Car and Gym."""
    loc = world.create_location
    hall = loc({"name": "Hall", "kind": "room", "parent": "home"})["id"]
    table = loc({"name": "Entry table", "kind": "zone", "parent": hall})["id"]
    bowl = loc({"name": "Key bowl", "kind": "spot", "parent": table})["id"]
    hooks = loc({"name": "Coat hooks", "kind": "zone", "parent": hall})["id"]
    kitchen = loc({"name": "Kitchen", "kind": "room", "parent": "home"})["id"]
    counter = loc({"name": "Counter", "kind": "zone", "parent": kitchen})["id"]
    bag = loc({"name": "Bag", "kind": "virtual", "parent": "home", "phrase": "In your bag"})["id"]
    car = loc({"name": "Car", "kind": "virtual", "parent": "home", "phrase": "In the car"})["id"]
    gym = loc({"name": "Gym", "kind": "virtual", "parent": "home", "phrase": "At the gym"})["id"]
    return {"hall": hall, "bowl": bowl, "hooks": hooks, "kitchen": kitchen, "counter": counter, "bag": bag,
            "car": car, "gym": gym}


def item(world, name: str, **extra) -> str:
    return world.create_item({"name": name, **extra})["id"]


def seen(world, iid: str, lid: str, minutes_ago: int = 0) -> str:
    at = (now() - timedelta(minutes=minutes_ago)).isoformat()
    return world.record_sighting({"item": iid, "location": lid, "seen_at": at})["commit"]


def head(world) -> str:
    return git(world, "rev-parse", "HEAD").strip()


@pytest.mark.scenario("SC-028-01")
def test_undo_a_sighting_restores_the_previous_place(empty_client):
    world = empty_client.app.state.world
    p = home(world)
    keys = item(world, "House keys")
    seen(world, keys, p["bowl"], minutes_ago=120)
    res = empty_client.post("/api/sightings", json={"item": keys, "location": p["counter"]})
    k, sighting = res.json()["commit"], res.json()["sighting"]
    day_file = next(f for f in git(world, "show", "--name-only", "--format=", k).split() if f.startswith("sightings/"))
    before = (world.repo.root / day_file).read_bytes()
    count = int(git(world, "rev-list", "--count", "HEAD"))

    undo = empty_client.post(f"/api/commits/{k}/undo")
    assert undo.status_code == 201, undo.text
    body = undo.json()
    assert body["undoes"] == k and body["kind"] == "move"
    assert body["done"] == "Undone: House keys → Key bowl of the entry table, Hall"
    assert body["items"] == [{"id": keys, "name": "House keys", "location_phrase": "Key bowl of the entry table, Hall"}]

    assert int(git(world, "rev-list", "--count", "HEAD")) == count + 1            # exactly one new commit
    subject, msg_body, trailers = split_message(git(world, "log", "-1", "--format=%B"))
    assert subject == "undo seen: House keys @ Kitchen / Counter"
    assert trailers["Kind"] == "move" and trailers["Undoes"] == k and trailers["Items"] == keys
    assert msg_body == "- House keys: Kitchen / Counter → Hall / Entry table / Key bowl (restored)"
    after = (world.repo.root / day_file).read_bytes()
    assert after.startswith(before)                                                # append-only
    added = [json.loads(line) for line in after[len(before):].decode().splitlines()]
    assert len(added) == 1 and added[0]["retracts"] == sighting["id"] and added[0]["item"] == keys
    assert world.repo.read_yaml(f"items/{keys}.yaml")["last_seen"]["location"] == p["bowl"]
    got = empty_client.get(f"/api/items/{keys}").json()
    assert got["location"]["id"] == p["bowl"] and got["last_seen"]["location"] == p["bowl"]
    assert world.store.commit(body["commit"])["undoes"] == k


@pytest.mark.scenario("SC-028-02")
def test_retracted_sightings_are_invisible_to_reads(world):
    p = home(world)
    keys = item(world, "House keys")
    seen(world, keys, p["hall"], minutes_ago=300)
    seen(world, keys, p["bowl"], minutes_ago=120)
    k = seen(world, keys, p["counter"])
    undo = world.undo_commit(k)["commit"]
    assert all(r["location"] != p["counter"] for r in world.previous(keys))
    assert [r["location"] for r in world.previous(keys)] == [p["hall"]]
    assert all(s["location"] != p["counter"] for s in world.sightings(keys))
    likely = world.likely(world.store.item(keys))
    assert likely["likely"][0]["location"] == p["bowl"]
    assert p["counter"] not in [x["location"] for x in likely["likely"]]
    for sha in (k, undo):                                    # "Where was everything then?" forgets it too
        row = next(r for r in world.world_at(sha)["items"] if r["item"]["id"] == keys)
        assert row["then"]["location"] == p["bowl"] and row["moved_since"] is False
    assert keys not in [i["id"] for i in world.store.items_seen_in([p["counter"]])]


@pytest.mark.scenario("SC-028-03")
def test_undo_a_check_restores_the_guess(world):
    p = home(world)
    umbrella = item(world, "Umbrella")
    seen(world, umbrella, p["hooks"], minutes_ago=600)
    seen(world, umbrella, p["bag"], minutes_ago=300)
    seen(world, umbrella, p["hooks"], minutes_ago=200)
    at = now()
    before = world.likely(world.store.item(umbrella), at=at)["likely"]
    c = world.record_check({"item": umbrella, "location": p["hooks"]})["commit"]
    assert git(world, "log", "-1", "--format=%s").strip() == "checked: Umbrella not at Coat hooks"
    assert world.likely(world.store.item(umbrella), at=at)["likely"] != before
    res = world.undo_commit(c)
    assert res["kind"] == "check" and res["done"] == "Undone: the “not there” check for Umbrella"
    after = world.likely(world.store.item(umbrella), at=at)["likely"]
    assert [x["location"] for x in after] == [x["location"] for x in before]
    assert all(abs(a["p"] - b["p"]) < 1e-9 for a, b in zip(after, before))
    assert git(world, "log", "-1", "--format=%s").strip() == "undo checked: Umbrella not at Coat hooks"


def gym_routine(world, p) -> tuple[str, list[str]]:
    things = [item(world, n) for n in ("Water bottle", "Headphones", "Running shoes")]
    for i, (t, lid) in enumerate(zip(things, (p["counter"], p["bowl"], p["hall"]))):
        seen(world, t, lid, minutes_ago=200 - i)
    rid = world.create_routine({"name": "Gym", "kind": "sport", "place": p["gym"],
                                "items": [{"item": t} for t in things]})["id"]
    return rid, things


@pytest.mark.scenario("SC-028-04")
def test_undo_a_routine_run(world):
    p = home(world)
    rid, things = gym_routine(world, p)
    places = {t: world.store.item(t)["last_seen"]["location"] for t in things}
    runs = world.routine_view(rid)["runs"]
    at = now().isoformat()
    usual = next(r["usual"] for r in world.event_suggestions(at)["routines"] if r["id"] == rid)
    run = world.run_routine(rid)
    r = run["commit"]
    assert world.routine_view(rid)["runs"] == runs + 1
    assert all(world.store.item(t)["last_seen"]["location"] == p["gym"] for t in things)

    res = world.undo_commit(r)
    assert res["kind"] == "event" and res["done"] == "Undone: Gym. 3 things are back where they were"
    assert git(world, "log", "-1", "--format=%s").strip() == "undo event: Gym (3 items)"
    assert {t: world.store.item(t)["last_seen"]["location"] for t in things} == places
    assert run["id"] not in [e["id"] for e in world.events()]
    assert world.routine_view(rid)["runs"] == runs
    assert next(x["usual"] for x in world.event_suggestions(at)["routines"] if x["id"] == rid) == usual
    with pytest.raises(DomainError) as again:
        world.undo_commit(r)
    assert again.value.status == 409 and again.value.code == "already_undone"
    with pytest.raises(DomainError) as gone:
        world.return_event(run["id"])
    assert gone.value.status == 404


@pytest.mark.scenario("SC-028-05")
def test_undo_a_pack_and_a_wash(world):
    p = home(world)
    passport, charger = item(world, "Passport"), item(world, "Charger")
    seen(world, passport, p["hall"], minutes_ago=100)
    seen(world, charger, p["counter"], minutes_ago=100)
    lid = world.create_list({"name": "Travel", "items": [passport, charger], "target": p["bag"]})["id"]
    pack = world.pack(lid, {}, everything=True)
    assert all(r["at_target"] for r in pack["list"]["rows"])
    world.undo_commit(pack["commit"])
    assert [r["at_target"] for r in world.list_view(lid)["rows"]] == [False, False]

    tee = item(world, "White tee", category="tops")
    world.wear_items({"items": [tee], "worn_at": (now() - timedelta(hours=5)).isoformat()})
    world.wear_items({"items": [tee], "worn_at": (now() - timedelta(hours=3)).isoformat()})
    laundry = lambda: next(g for g in world.wardrobe()["garments"] if g["item"]["id"] == tee)["laundry"]  # noqa: E731
    assert laundry()["wears_since_wash"] == 2 and laundry()["state"] == "needs_wash"
    w = world.record_washes({"items": [tee]})["commit"]
    assert laundry()["wears_since_wash"] == 0
    res = world.undo_commit(w)
    assert res["kind"] == "laundry" and res["done"] == "Undone: washed White tee"
    assert laundry()["wears_since_wash"] == 2 and laundry()["state"] == "needs_wash" and laundry()["last_washed"] is None


@pytest.mark.scenario("SC-028-06")
def test_undo_refusals_leave_head_alone(empty_client):
    world = empty_client.app.state.world
    p = home(world)
    keys = item(world, "House keys")
    edit = world.update_item(keys, {"notes": "blue keyring"})["commit"]
    old = world.record_sighting({"item": keys, "location": p["bowl"]}, now() - timedelta(hours=25))["commit"]
    fresh = seen(world, keys, p["counter"])
    undone = world.undo_commit(fresh)["commit"]
    rid, _ = gym_routine(world, p)
    trip = world.run_routine(rid)
    back = world.return_event(trip["id"])["commit"]
    cases = [(edit, 422, "not_undoable"), (old, 409, "too_old"), (undone, 422, "not_undoable"),
             (fresh, 409, "already_undone"), (trip["commit"], 409, "undo_return_first"),
             ("HEAD~1;rm", 422, "validation_error"), ("0123456789abcdef", 404, "not_found")]
    top = head(world)
    for sha, status, code in cases:
        res = empty_client.post(f"/api/commits/{sha}/undo")
        assert (res.status_code, res.json()["error"]) == (status, code), (sha, res.text)
        assert res.json()["detail"]
        assert head(world) == top
    assert "Back from Gym" in empty_client.post(f"/api/commits/{trip['commit']}/undo").json()["detail"]
    # Undo the way back first, and then the trip can be undone.
    assert empty_client.post(f"/api/commits/{back}/undo").status_code == 201
    assert empty_client.post(f"/api/commits/{trip['commit']}/undo").status_code == 201


@pytest.mark.scenario("SC-028-07")
def test_rebuild_reproduces_the_snapshot_with_retractions(world):
    p = home(world)
    keys, umbrella, tee = item(world, "House keys"), item(world, "Umbrella"), item(world, "White tee", category="tops")
    seen(world, keys, p["bowl"], minutes_ago=60)
    world.undo_commit(seen(world, keys, p["car"]))
    seen(world, umbrella, p["hooks"], minutes_ago=60)
    world.undo_commit(world.record_check({"item": umbrella, "location": p["hooks"]})["commit"])
    rid, _ = gym_routine(world, p)
    world.undo_commit(world.run_routine(rid)["commit"])
    world.undo_commit(world.wear_items({"items": [tee]})["commit"])
    world.wear_items({"items": [tee]})
    world.undo_commit(world.record_washes({"items": [tee]})["commit"])
    use = world.record_uses({"items": [keys]})["uses"][0]["id"]
    world.retract_use(use)                                   # the Today chip's way still works
    before = world.store.snapshot()
    assert {r[2] for r in before["retractions"]} == {"sightings", "checks", "uses", "laundry", "events"}
    world.rebuild()
    assert world.store.snapshot() == before


@pytest.mark.scenario("SC-028-08")
def test_commits_read_as_sentences(world, sample):
    p = home(world)
    bottle, airpods = item(world, "Water bottle"), item(world, "AirPods Pro")
    seen(world, bottle, p["bag"])
    world.record_check({"item": airpods, "location": p["bag"]})
    rid, _ = gym_routine(world, p)
    world.run_routine(rid)
    names = ["Passport", "USB-C charger", "MacBook charger", "Power bank", "Sunglasses"]
    lid = world.create_list({"name": "Travel", "items": [item(world, n) for n in names], "target": p["bag"]})["id"]
    world.pack(lid, {}, everything=True)
    keys = item(world, "House keys")
    world.undo_commit(seen(world, keys, p["bowl"]))
    by_subject = {c["subject"]: c["sentence"] for c in world.commits(limit=200)["commits"]}
    assert by_subject["seen: Water bottle @ Bag"] == "You saw Water bottle in your bag"
    assert by_subject["checked: AirPods Pro not at Bag"] == "You looked for AirPods Pro – not in your bag"
    assert by_subject["event: Gym (3 items)"] == "You went to the gym with 3 things"
    assert by_subject["packed: Travel (5 items) → Bag"] == "You packed 5 things for Travel into your bag"
    assert by_subject["undo seen: House keys @ Hall / Entry table / Key bowl"] == "You undid: seen House keys"
    assert by_subject["seen: House keys @ Hall / Entry table / Key bowl"] == \
        "You saw House keys at the key bowl of the entry table, Hall"
    assert by_subject["place: add Key bowl (Hall / Entry table)"] == "You added the place Key bowl in Hall / Entry table"

    rows, before = [], None
    while True:                                              # every commit in the sample home
        page = sample.commits(limit=200, before=before)
        rows += page["commits"]
        if page["next"] is None:
            break
        before = page["next"]
    assert len(rows) == int(git(sample, "rev-list", "--count", "HEAD"))
    for r in rows:
        assert r["sentence"] and r["sentence"] != r["subject"] and not r["sentence"].startswith("Change:"), r["subject"]
    assert any(r["sentence"].startswith("You came back from the gym with") for r in rows)
    assert any(r["sentence"].startswith("You wore your Office blue outfit") for r in rows)
    recent = sample.summary()["recent"]
    assert recent and all(r["sha"] == r["commit"] and r["sentence"] != r["message"] and isinstance(r["items"], list)
                          for r in recent)


@pytest.mark.scenario("SC-028-09")
def test_commit_detail_lists_field_changes(world):
    p = home(world)
    keys = item(world, "House keys")
    seen(world, keys, p["bowl"], minutes_ago=60)
    move = seen(world, keys, p["car"])
    change = next(c for c in world.commit_detail(move)["changes"] if c["object"] == "item")
    assert {"field": "Where", "before": "Key bowl of the entry table, Hall", "after": "In the car"} in change["field_changes"]
    assert [f["field"] for f in change["field_changes"]] == ["Where", "Seen"]
    edit = world.update_item(keys, {"notes": "behind the monitor"})["commit"]
    change = next(c for c in world.commit_detail(edit)["changes"] if c["object"] == "item")
    assert change["field_changes"] == [{"field": "Notes", "before": None, "after": "behind the monitor"}]
    undo = world.undo_commit(move)["commit"]
    detail = world.commit_detail(undo)
    log = next(c for c in detail["changes"] if c["object"] == "log")
    assert log["lines"] == ["Took back: House keys → Car"]
    change = next(c for c in detail["changes"] if c["object"] == "item")
    assert change["field_changes"][0] == {"field": "Where", "before": "In the car",
                                          "after": "Key bowl of the entry table, Hall"}


@pytest.mark.scenario("SC-028-10")
def test_commit_rows_say_whether_they_can_be_undone(client):
    world = client.app.state.world
    keys, bowl, umbrella = "house-keys", world.locations["hall-entry-table-key-bowl"]["id"], "umbrella"
    sighting = client.post("/api/sightings", json={"item": keys, "location": bowl}).json()["commit"]
    edit = client.patch(f"/api/items/{keys}", json={"notes": "blue keyring"}).json()["commit"]
    check = client.post("/api/checks", json={"item": umbrella, "location": bowl}).json()["commit"]
    undo = client.post(f"/api/commits/{check}/undo").json()["commit"]
    page = client.get("/api/commits?limit=10").json()
    assert page["since"] == min(c["day"] for c in world.store.commits(limit=100_000))   # "214 changes since 8 Sep"
    assert page["since"] < now().date().isoformat()                              # the sample is backdated
    rows = {c["sha"]: c for c in page["commits"]}
    assert rows[sighting]["undoable"] is True and rows[sighting]["undone_by"] is None
    assert rows[edit]["undoable"] is False and rows[edit]["undo_blocked"] is None
    assert rows[check]["undoable"] is False and rows[check]["undone_by"] == undo
    assert rows[undo]["undoable"] is False and rows[undo]["undoes"] == check
    assert rows[undo]["sentence"] == "You undid: checked Umbrella"
    assert client.get(f"/api/commits/{check}").json()["undone_by"] == undo
    old = [c for c in client.get("/api/commits?kind=move&limit=200").json()["commits"] if c["sha"] != sighting]
    stale = [c for c in old if now() - parse_dt(c["at"]) > timedelta(hours=24)]
    assert stale and all(c["undoable"] is False and c["undo_blocked"] == "too_old" for c in stale)


@pytest.mark.scenario("SC-028-11")
def test_a_run_says_how_many_moved_and_how_many_were_already_there(empty_client):
    world = empty_client.app.state.world
    p = home(world)
    rid, things = gym_routine(world, p)
    seen(world, things[0], p["gym"])
    res = empty_client.post(f"/api/routines/{rid}/run")
    assert res.status_code == 201
    assert (res.json()["moved"], res.json()["already_there"]) == (2, 1)
    ev = empty_client.post("/api/events", json={"title": "Car", "place": p["car"], "items": things[:1]}).json()
    assert (ev["moved"], ev["already_there"]) == (1, 0)
