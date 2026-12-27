"""Spec 032: routines you can look at before you go, a leaving guard ("you're leaving without your keys"),
open trips, routine rhythm, lists that need an explicit pack and can unpack, and the outfit streak."""
from datetime import timedelta

import pytest

from .conftest import build_room, git
from lastseen.errors import DomainError
from lastseen.events import WEEKDAYS, routine_rhythm, usual_companions
from lastseen.util import iso, now

sc = pytest.mark.scenario
HEADPHONES = "sony-wh-1000xm5-headphones"


def head(world) -> str:
    return git(world, "rev-parse", "HEAD").strip()


def count(world) -> int:
    return int(git(world, "rev-list", "--count", "HEAD"))


def last_commit(client) -> dict:
    return client.get("/api/commits", params={"limit": 1}).json()["commits"][0]


@pytest.fixture
def gym_home(world):
    """An empty home with a gym, a Gym routine (water bottle) and five past runs: the gym card came on the
    three oldest, a towel on the two newest. Everything is back on the shelf now."""
    ids = build_room(world)
    ids["gym"] = world.create_location({"name": "Gym", "kind": "virtual", "phrase": "At the gym"})["id"]
    items = {n: world.create_item({"name": n})["id"] for n in ("Water bottle", "Gym card", "Towel")}
    t = now()
    for n in items:
        world.record_sighting({"item": items[n], "location": ids["shelf"], "seen_at": iso(t - timedelta(days=9))})
    rid = world.create_routine({"name": "Gym", "kind": "sport", "place": ids["gym"],
                                "items": [{"item": items["Water bottle"]}]})["id"]
    for k, extra in enumerate(["Gym card", "Gym card", "Gym card", "Towel", "Towel"]):
        world.run_routine(rid, {"at": iso(t - timedelta(days=6 - k)), "add": [items[extra]]})
    world.record_bulk({"items": list(items.values()), "location": ids["shelf"]})
    return world, ids, items, rid


# ── the run sheet ─────────────────────────────────────────────────────────────
@sc("SC-032-01")
def test_a_dry_run_writes_nothing(client):
    w = client.app.state.world
    client.post("/api/sightings", json={"item": "running-shoes", "location": "gym"})
    h, n = head(w), count(w)
    r = client.post("/api/routines/gym/run?dry=1", json={})
    assert r.status_code == 200, r.text
    out = r.json()
    assert head(w) == h and count(w) == n
    moves = {m["item"]: m for m in out["moves"]}
    assert list(moves) == ["water-bottle", HEADPHONES, "running-shoes"]
    for iid, m in moves.items():
        last = w.store.item(iid)["last_seen"]
        assert m["from"] == last["location"] and m["from_phrase"] == w.phrase(last["location"])
        assert m["to"] == "gym" and m["to_phrase"] == "At the gym" and m["name"]
    assert moves["running-shoes"]["already_there"] is True and moves["water-bottle"]["already_there"] is False
    assert out["routine"] == "gym" and out["title"] == "Gym" and out["place_phrase"] == "At the gym"
    assert out["skipped"] == [] and isinstance(out["missing"], list)


@sc("SC-032-02")
def test_skip_leaves_things_where_they_are(client):
    w = client.app.state.world
    before = w.store.item(HEADPHONES)["last_seen"]
    dry = client.post("/api/routines/gym/run?dry=1", json={"skip": [HEADPHONES]}).json()
    assert [m["item"] for m in dry["moves"]] == ["water-bottle", "running-shoes"]
    n = count(w)
    r = client.post("/api/routines/gym/run", json={"skip": [HEADPHONES]})
    assert r.status_code == 201, r.text
    out = r.json()
    assert count(w) == n + 1 and len(out["moves"]) == 2
    assert out["moved"] + out["already_there"] == 2
    assert out["skipped"] == [{"id": HEADPHONES, "name": "Sony WH-1000XM5 headphones", "exists": True}]
    body = git(w, "show", "-s", "--format=%B", "HEAD")
    assert body.startswith("event: Gym (2 items)") and "Sony" not in body
    assert sum(1 for line in body.splitlines() if line.startswith("- ")) == 2
    assert w.store.item(HEADPHONES)["last_seen"] == before


# ── the leaving guard ─────────────────────────────────────────────────────────
@sc("SC-032-03")
def test_leaving_guard_lists_a_critical_thing_that_isnt_coming(client):
    w = client.app.state.world
    # The sample sees the keys at 07:50 today, which the seed skips before 07:50: by 6:00 they're likelier in the bag.
    w.record_sighting({"item": "house-keys", "location": "hall-entry-table-key-bowl"})
    rows = [r for r in w.routines["office-by-car"]["items"] if r["item"] != "house-keys"]
    assert client.patch("/api/routines/office-by-car", json={"items": rows}).status_code == 200
    h = head(w)
    out = client.post("/api/routines/office-by-car/run?dry=1", json={}).json()
    assert head(w) == h
    missing = {m["item"]: m for m in out["missing"]}
    keys = missing["house-keys"]
    assert keys["reason"] == "critical" and keys["name"] == "House keys"
    assert keys["likely_place"] == "hall-entry-table-key-bowl"
    assert keys["phrase"] == "Key bowl of the entry table, Hall" and 0 < keys["p"] <= 1
    assert "passport" not in missing                         # critical, but it never went out with you
    assert "car-key-fob" not in missing                      # it's on the routine
    added = client.post("/api/routines/office-by-car/run?dry=1", json={"add": ["house-keys"]}).json()
    assert "house-keys" not in {m["item"] for m in added["missing"]}
    assert {m["item"]: m["to"] for m in added["moves"]}["house-keys"] == "office"
    assert head(w) == h


@sc("SC-032-04")
def test_leaving_guard_lists_what_usually_comes(gym_home):
    world, ids, it, rid = gym_home
    h = head(world)
    out = world.run_routine(rid, {}, dry=True)
    assert head(world) == h
    missing = {m["item"]: m for m in out["missing"]}
    card = missing[it["Gym card"]]
    assert card["reason"] == "usually comes" and card["share"] == 0.6
    assert card["phrase"] == world.phrase(ids["shelf"])
    assert it["Towel"] not in missing                        # 2 of 5 isn't "usually"


@sc("SC-032-04")
def test_usual_companions_is_plain_counting():
    def run(*items):
        return {"moves": [{"item": i} for i in items]}
    runs = [run("bottle", "card"), run("bottle", "card"), run("bottle", "card", "towel"), run("bottle", "towel"),
            run("bottle"), run("bottle", "towel"), run("bottle", "towel")]           # newest first
    got = usual_companions(runs, {"bottle"})
    assert got == [{"item": "card", "share": 0.6, "count": 3, "of": 5}]               # the 2 oldest don't count
    assert usual_companions(runs, {"bottle", "card"}) == []
    assert usual_companions([run("bottle", "card")], set()) == []                      # one run isn't a habit
    assert [c["item"] for c in usual_companions(runs[:2], {"bottle"})] == ["card"]


@sc("SC-032-05")
def test_quick_preview_says_what_you_forgot(sample):
    t = now()
    for k in range(3):
        sample.run_routine("gym", {"at": iso(t - timedelta(days=3 - k, hours=1)), "add": ["gym-card"]})
    sample.record_sighting({"item": "gym-card", "location": "hall-coat-hooks"})
    h = head(sample)
    p = sample.quick("going to the gym with water bottle")
    assert head(sample) == h and p["ready"] and not p["applied"]
    assert p["routine"] == {"id": "gym", "name": "Gym"}
    assert p["item_ids"] == ["water-bottle", HEADPHONES, "running-shoes"]
    assert [m["item"] for m in p["moves"]] == p["item_ids"] and all(m["to"] == "gym" for m in p["moves"])
    forgot = {f["item"]: f for f in p["forgot"]}
    assert forgot["gym-card"]["reason"] == "usually comes"

    extra = sample.quick("going to the gym with water bottle and umbrella")
    assert extra["item_ids"] == ["water-bottle", HEADPHONES, "running-shoes", "umbrella"]
    done = sample.quick("going to the gym with water bottle and umbrella", apply=True)
    ev = sample.store.event(done["event"]["id"])
    assert ev["routine"] == "gym" and ev["source"] == "typed" and len(ev["moves"]) == 4
    assert sample.store.item("umbrella")["last_seen"]["location"] == "gym"


# ── you're out ────────────────────────────────────────────────────────────────
@sc("SC-032-06")
def test_open_events(client):
    w = client.app.state.world
    assert client.get("/api/events/open").json() == []            # the sample brought everything back
    run = client.post("/api/routines/gym/run", json={"at": iso(now() - timedelta(minutes=50))}).json()
    opened = client.get("/api/events/open").json()
    assert [e["id"] for e in opened] == [run["id"]]
    e = opened[0]
    assert e["title"] == "Gym" and e["routine"] == "gym" and e["routine_name"] == "Gym" and 0.8 < e["hours"] < 0.9
    assert {a["item"] for a in e["away"]} == {m["item"] for m in run["moves"] if m["returnable"]}
    assert all(a["phrase"] == "At the gym" and a["name"] for a in e["away"])
    assert client.post(f"/api/events/{run['id']}/return", json={}).status_code == 201
    assert client.get("/api/events/open").json() == []

    again = client.post("/api/routines/gym/run", json={}).json()
    assert [e["id"] for e in client.get("/api/events/open").json()] == [again["id"]]
    assert client.post(f"/api/commits/{again['commit']}/undo").status_code == 201
    assert client.get("/api/events/open").json() == []
    assert w.store.event(again["id"])["retracted"]


@sc("SC-032-06")
def test_a_trip_from_four_days_ago_isnt_open(world):
    ids = build_room(world)
    gym = world.create_location({"name": "Gym", "kind": "virtual", "phrase": "At the gym"})["id"]
    bottle = world.create_item({"name": "Water bottle"})["id"]
    world.record_sighting({"item": bottle, "location": ids["shelf"], "seen_at": iso(now() - timedelta(days=10))})
    rid = world.create_routine({"name": "Gym", "place": gym, "items": [{"item": bottle}]})["id"]
    old = world.run_routine(rid, {"at": iso(now() - timedelta(days=4))})
    assert old["can_return"]                                         # still away, but from 4 days ago
    assert world.open_events() == []
    assert [e["id"] for e in world.open_events(hours=120)] == [old["id"]]


# ── rhythm ────────────────────────────────────────────────────────────────────
@sc("SC-032-07")
def test_routine_rhythm(world):
    ids = build_room(world)
    gym = world.create_location({"name": "Gym", "kind": "virtual", "phrase": "At the gym"})["id"]
    bottle = world.create_item({"name": "Water bottle"})["id"]
    world.record_sighting({"item": bottle, "location": ids["shelf"], "seen_at": iso(now() - timedelta(days=30))})
    rid = world.create_routine({"name": "Gym", "place": gym, "items": [{"item": bottle}]})["id"]
    t = now()
    for weeks in (2, 1, 0):
        world.run_routine(rid, {"at": iso(t - timedelta(weeks=weeks))})
    r = {x["id"]: x for x in world.all_routines()}[rid]
    assert r["runs"] == 3 and r["streak_weeks"] == 3 and r["per_week"] == 0.75
    assert r["last_8_weeks"] == [0, 0, 0, 0, 0, 1, 1, 1]
    assert r["usual_days"] == [WEEKDAYS[t.astimezone().weekday()]]


@sc("SC-032-07")
def test_rhythm_counts_local_iso_weeks():
    from datetime import date, datetime
    today = date(2026, 10, 1)                                       # a Thursday
    def at(d, hhmm="18:00"):
        return datetime.fromisoformat(f"{d}T{hhmm}").astimezone()
    times = [at("2026-09-29"), at("2026-09-24"), at("2026-09-22"), at("2026-09-15"), at("2026-08-20")]
    r = routine_rhythm(times, today)
    assert r["last_8_weeks"] == [0, 1, 0, 0, 0, 1, 2, 1]
    assert r["streak_weeks"] == 3 and r["per_week"] == 1.0 and r["usual_days"] == ["Tue", "Thu"]
    # nothing yet this week: the streak counts from last week
    assert routine_rhythm(times[1:], today)["streak_weeks"] == 2
    assert routine_rhythm([], today) == {"per_week": 0.0, "streak_weeks": 0, "last_8_weeks": [0] * 8, "usual_days": []}


@sc("SC-032-13")
def test_usually_now(gym_home):
    world, ids, it, rid = gym_home
    other = world.create_routine({"name": "Errands", "place": ids["bag"], "items": [{"item": it["Towel"]}]})["id"]
    t = now()
    for weeks in (3, 2, 1):
        world.run_routine(rid, {"at": iso(t - timedelta(weeks=weeks))})
    got = world.event_suggestions()["routines"]
    assert got[0]["id"] == rid and got[0]["usual"] == 3 and got[0]["around"] == f"{t.astimezone():%H:%M}"
    assert {r["id"]: r for r in got}[other]["around"] is None


# ── lists ─────────────────────────────────────────────────────────────────────
@sc("SC-032-08")
def test_pack_needs_an_explicit_choice(client):
    w = client.app.state.world
    h = head(w)
    r = client.post("/api/lists/travel/pack", json={})
    assert r.status_code == 422 and r.json()["error"] == "validation_error" and head(w) == h
    assert client.post("/api/lists/travel/pack").status_code == 422 and head(w) == h
    todo = [row["item"]["id"] for row in client.get("/api/lists/travel").json()["rows"] if not row["at_target"]]
    n = count(w)
    r = client.post("/api/lists/travel/pack?all=1", json={})
    assert r.status_code == 201, r.text
    assert r.json()["count"] == len(todo) and count(w) == n + 1
    assert all(row["at_target"] for row in r.json()["list"]["rows"])


@sc("SC-032-09")
def test_unpack_returns_things_to_where_they_were(client):
    w = client.app.state.world
    drawer = "room-1-desk-drawer-1"
    client.post("/api/sightings", json={"item": "passport", "location": drawer})
    assert client.post("/api/lists/travel/pack", json={"items": ["passport"]}).status_code == 201
    assert w.store.item("passport")["last_seen"]["location"] == "bag"
    row = {r["item"]["id"]: r for r in client.get("/api/lists/travel").json()["rows"]}["passport"]
    assert row["at_target"] and row["unpack_to"] == {"id": drawer, "phrase": "Drawer 1 of the desk, Room 1"}
    n = count(w)
    r = client.post("/api/lists/travel/unpack", json={"items": ["passport"]})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["count"] == 1 and count(w) == n + 1
    assert out["moves"] == [{"item": "passport", "name": "Passport", "to": drawer,
                             "to_phrase": "Drawer 1 of the desk, Room 1"}]
    assert git(w, "log", "-1", "--format=%s").strip() == "unpacked: Passport ← Bag"
    row = last_commit(client)
    assert row["kind"] == "move" and row["undoable"]
    assert row["sentence"] == "You took Passport out of the bag and put it back at Drawer 1 of the desk, Room 1"
    assert w.store.item("passport")["last_seen"]["location"] == drawer
    assert not {r["item"]["id"]: r for r in out["list"]["rows"]}["passport"]["at_target"]

    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap

    assert client.post(f"/api/commits/{out['commit']}/undo").status_code == 201
    assert w.store.item("passport")["last_seen"]["location"] == "bag"
    assert git(w, "log", "-1", "--format=%s").strip() == "undo unpacked: Passport ← Bag"
    assert last_commit(client)["kind"] == "move"

    there = client.post("/api/lists/travel/unpack", json={"items": ["passport"], "to": "hall-entry-table-key-bowl"})
    assert there.status_code == 201 and w.store.item("passport")["last_seen"]["location"] == "hall-entry-table-key-bowl"


@sc("SC-032-09")
def test_unpack_refusals_write_nothing(client):
    w = client.app.state.world
    adapter = client.post("/api/items", json={"name": "Travel adapter", "location": "bag"}).json()["id"]
    items = client.get("/api/lists/travel").json()["items"]
    client.patch("/api/lists/travel", json={"items": [*items, adapter]})
    client.post("/api/lists/travel/pack", json={"items": ["passport"]})
    h = head(w)
    for body, status, code in [
        ({"items": ["house-keys"]}, 422, "not_on_list"),
        ({"items": ["sunglasses"]}, 422, "not_packed"),                 # in the car, not in the bag
        ({"items": [adapter]}, 422, "no_earlier_place"),
        ({"items": ["passport"], "to": "home"}, 422, "too_vague"),
        ({"items": ["passport"], "to": "bag"}, 422, "validation_error"),
        ({"items": []}, 422, "validation_error"),
    ]:
        r = client.post("/api/lists/travel/unpack", json=body)
        assert (r.status_code, r.json()["error"]) == (status, code), (body, r.text)
    assert head(w) == h
    assert client.post("/api/lists/leaving-the-house/unpack", json={"items": ["nope"]}).status_code == 422
    with pytest.raises(DomainError) as e:
        w.unpack("nowhere", {"items": ["passport"]})
    assert e.value.status == 404


# ── routine rows ──────────────────────────────────────────────────────────────
@sc("SC-032-10")
def test_routine_rows_show_where_things_are_now(gym_home):
    world, ids, it, rid = gym_home
    r = world.routine_view(rid)
    row = r["rows"][0]
    assert row["now"] == ids["shelf"] and row["now_phrase"] == world.phrase(ids["shelf"])
    assert row["last_seen_ago"] == "just now"
    adds = r["suggested_additions"]
    assert [(a["item"]["id"], a["count"], a["of"]) for a in adds] == [(it["Gym card"], 3, 5)]


@sc("SC-032-10")
def test_routine_rows_in_the_api(client):
    rows = {r["id"]: r for r in client.get("/api/routines").json()}["gym"]["rows"]
    for row in rows:
        assert row["now_phrase"] and row["last_seen_ago"].endswith(("ago", "now"))


# ── wardrobe ──────────────────────────────────────────────────────────────────
@sc("SC-032-14")
def test_outfit_streak(world):
    tee = world.create_item({"name": "White tee", "category": "tops"})["id"]
    t = now()
    for d in (3, 2, 1):
        world.wear_items({"items": [tee], "worn_at": iso(t - timedelta(days=d))})
    assert world.wardrobe()["wear_streak"] == 3                      # nothing today yet: counts from yesterday
    world.wear_items({"items": [tee]})
    assert world.wardrobe()["wear_streak"] == 4
    world.record_uses({"items": [world.create_item({"name": "Watch"})["id"]], "used_at": iso(t - timedelta(days=4))})
    assert world.wardrobe()["wear_streak"] == 4                      # a use isn't a wear


# ── editing with an archived thing on it ─────────────────────────────────────
@sc("SC-032-17")
def test_editing_keeps_an_archived_thing_that_was_already_there(client):
    """× on a list row and Add under "Suggested additions" send the whole list or routine back, archived things
    included (the rows hide them). That must save; a newly added archived thing is still refused."""
    w = client.app.state.world
    items = client.get("/api/lists/travel").json()["items"]
    assert client.delete("/api/items/passport").status_code in (200, 204)
    keep = [i for i in items if i != "sunglasses"]                      # × on Sunglasses
    r = client.patch("/api/lists/travel", json={"items": keep})
    assert r.status_code == 200, r.text
    assert "passport" in r.json()["items"] and "passport" not in {x["item"]["id"] for x in r.json()["rows"]}
    gym = w.routines["gym"]["items"]
    assert client.delete("/api/items/water-bottle").status_code in (200, 204)
    r = client.patch("/api/routines/gym", json={"items": [*gym, {"item": "umbrella"}]})
    assert r.status_code == 200, r.text
    assert [x["item"] for x in r.json()["items"]] == [*[x["item"] for x in gym], "umbrella"]
    h = head(w)
    r = client.patch("/api/routines/office-by-car", json={"items": [{"item": "passport"}]})
    assert r.status_code == 404 and head(w) == h                       # not on it before: archived things can't join
    r = client.patch("/api/lists/leaving-the-house", json={"items": ["passport"]})
    assert r.status_code == 404 and head(w) == h


@sc("SC-032-18")
def test_dry_run_rows_say_what_is_critical(client):
    out = client.post("/api/routines/office-by-car/run?dry=1", json={}).json()
    rows = {m["item"]: m for m in out["moves"]}
    assert rows["house-keys"]["critical"] is True
    assert rows["airpods-pro"]["critical"] is False


@sc("SC-032-19")
def test_a_run_today_is_not_a_habit_yet(gym_home):
    world, ids, it, rid = gym_home
    other = world.create_routine({"name": "Errands", "place": ids["bag"], "items": [{"item": it["Towel"]}]})["id"]
    t = now()
    for weeks in (3, 2, 1):
        world.run_routine(rid, {"at": iso(t - timedelta(weeks=weeks))})
    world.run_routine(other, {"at": iso(t - timedelta(minutes=5))})
    got = {r["id"]: r for r in world.event_suggestions()["routines"]}
    assert world.event_suggestions()["routines"][0]["id"] == rid and got[rid]["usual"] == 3
    assert got[other]["usual"] == 0 and got[other]["around"] is None
