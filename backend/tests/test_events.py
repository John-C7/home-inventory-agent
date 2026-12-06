"""Spec 021: events. One real-world moment ("Office by car") is one commit that moves many
things, with one blob per object. Routines, the way back, events from a photo, and typed events."""
import io
from datetime import timedelta

import pytest
from PIL import Image

from .conftest import build_room, git
from lastseen.errors import DomainError
from lastseen.util import iso, now


@pytest.fixture
def home(world):
    ids = build_room(world)
    ids["office"] = world.create_location({"name": "Office", "kind": "virtual", "phrase": "At the office"})["id"]
    ids["car"] = world.create_location({"name": "Car", "kind": "virtual", "phrase": "In the car"})["id"]
    items = {n: world.create_item({"name": n})["id"] for n in ("Wallet", "House keys", "Laptop", "Car key fob")}
    for n in items:
        world.record_sighting({"item": items[n], "location": ids["shelf"]})
    return world, ids, items


def jpeg(taken="2026:09:28 07:45:00", offset="+05:30") -> bytes:
    exif = Image.Exif()
    exif.get_ifd(0x8769)[36867] = taken                 # DateTimeOriginal
    if offset:
        exif.get_ifd(0x8769)[36881] = offset            # OffsetTimeOriginal
    exif.get_ifd(0x8825)[2] = (52.0, 31.0, 12.0)        # GPS latitude: must not survive
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (90, 120, 160)).save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


@pytest.mark.scenario("SC-021-01")
def test_an_event_is_one_commit_with_a_blob_per_object(home):
    world, ids, it = home
    ev = world.create_event({"title": "Office by car", "kind": "trip", "place": ids["office"],
                             "moves": [{"item": it["Wallet"], "to": ids["bag"]}, {"item": it["Laptop"]},
                                       {"item": it["Car key fob"], "to": ids["car"]}]})
    sha = ev["commit"]
    files = sorted(git(world, "show", "--name-only", "--format=", sha).split())
    assert [f for f in files if f.startswith("items/")] == sorted(f"items/{i}.yaml" for i in
                                                                 (it["Wallet"], it["Laptop"], it["Car key fob"]))
    assert any(f.startswith("events/") for f in files) and any(f.startswith("sightings/") for f in files)
    assert len(git(world, "rev-list", f"{sha}^..{sha}").split()) == 1
    blobs = {git(world, "rev-parse", f"{sha}:items/{i}.yaml").strip() for i in (it["Wallet"], it["Laptop"])}
    assert len(blobs) == 2                                                    # each object its own new blob
    doc = world.store.item(it["Laptop"])
    assert doc["last_seen"]["event"] == ev["id"] and doc["last_seen"]["location"] == ids["office"]
    msg = git(world, "show", "-s", "--format=%B", sha)
    assert msg.startswith("event: Office by car (3 items)\n\n- ") and f"Event: {ev['id']}" in msg
    assert "- Wallet: Room 1 / Desk / Top shelf → Bag" in msg
    moves = {m["item"]: m for m in ev["moves"]}
    assert moves[it["Wallet"]]["from"] == ids["shelf"] and moves[it["Car key fob"]]["to"] == ids["car"]
    assert git(world, "log", "--format=%h", f"--grep=Event: {ev['id']}").split() == [sha[:7]]


@pytest.mark.scenario("SC-021-02")
def test_event_validation(home):
    world, ids, it = home
    bad = [({"title": "", "items": [it["Wallet"]], "place": ids["bag"]}, 422),
           ({"title": "Gym", "items": [], "place": ids["bag"]}, 422),
           ({"title": "Gym", "items": [it["Wallet"]], "place": "home"}, 422),
           ({"title": "Gym", "items": [it["Wallet"]]}, 422),                     # where did it go?
           ({"title": "Gym", "items": ["nope"], "place": ids["bag"]}, 404),
           ({"title": "Gym", "items": [it["Wallet"]], "place": ids["bag"], "kind": "party"}, 422),
           ({"title": "Gym", "items": [it["Wallet"]], "place": ids["bag"],
             "at": iso(now() + timedelta(hours=2))}, 422)]
    head = git(world, "rev-parse", "HEAD")
    for data, status in bad:
        with pytest.raises(DomainError) as e:
            world.create_event(data)
        assert e.value.status == status
    assert git(world, "rev-parse", "HEAD") == head                            # nothing was written
    ev = world.create_event({"title": "Gym", "items": [it["Wallet"], it["Wallet"]], "place": ids["bag"]})
    assert len(ev["moves"]) == 1


@pytest.mark.scenario("SC-021-03")
def test_the_way_back(home):
    world, ids, it = home
    world.record_sighting({"item": it["House keys"], "location": ids["ntop"]})
    ev = world.create_event({"title": "Gym", "place": ids["bag"], "items": [it["Wallet"], it["House keys"], it["Laptop"]]})
    world.record_sighting({"item": it["Laptop"], "location": ids["office"]})   # it moved on since
    assert world.event_view(world.store.event(ev["id"]))["can_return"] is True
    back = world.return_event(ev["id"])
    assert back["title"] == "Back from Gym" and back["returns"] == ev["id"]
    assert [s["id"] for s in back["skipped"]] == [it["Laptop"]]
    assert world.store.item(it["Wallet"])["last_seen"]["location"] == ids["shelf"]
    assert world.store.item(it["House keys"])["last_seen"]["location"] == ids["ntop"]
    assert world.store.item(it["Laptop"])["last_seen"]["location"] == ids["office"]
    for eid, code in ((ev["id"], "already_returned"), (back["id"], "is_a_return")):
        with pytest.raises(DomainError) as e:
            world.return_event(eid)
        assert e.value.code == code
    same = world.create_event({"title": "Tidy", "place": ids["shelf"], "items": [it["Wallet"]]})   # already there
    assert world.event_view(world.store.event(same["id"]))["can_return"] is False
    lone = world.create_event({"title": "Car", "place": ids["car"], "items": [it["Car key fob"]]})
    world.record_sighting({"item": it["Car key fob"], "location": ids["shelf"]})
    with pytest.raises(DomainError) as e:
        world.return_event(lone["id"])
    assert e.value.code == "nothing_to_return"


@pytest.mark.scenario("SC-021-04")
def test_routines(home):
    world, ids, it = home
    r = world.create_routine({"name": "Office by car", "kind": "trip", "place": ids["office"],
                              "items": [{"item": it["Laptop"]}, {"item": it["Wallet"], "to": ids["bag"]}]})
    assert git(world, "log", "-1", "--format=%s") == "routine: add Office by car (2 items)\n"
    assert r["rows"][1]["to"] == ids["bag"] and r["runs"] == 0
    ev = world.run_routine(r["id"], {"skip": [it["Wallet"]]})
    assert ev["source"] == "routine" and ev["routine"] == r["id"] and ev["routine_name"] == "Office by car"
    assert [m["item"] for m in ev["moves"]] == [it["Laptop"]]
    assert world.routine_view(r["id"])["runs"] == 1
    world.update_routine(r["id"], {"name": "Office"})
    assert world.routines[r["id"]]["name"] == "Office"
    with pytest.raises(DomainError):
        world.create_routine({"name": "Nowhere", "items": [{"item": it["Laptop"]}]})   # no place at all
    world.delete_routine(r["id"])
    assert r["id"] not in world.routines


@pytest.mark.scenario("SC-021-05")
def test_an_event_from_a_photo_takes_its_time_and_drops_its_metadata(home):
    world, ids, it = home
    draft = world.event_photo(jpeg())
    assert draft["taken_at"] == "2026-09-28T07:45:00+05:30"
    stored = Image.open(world.blobs / draft["photo"][:2] / f"{draft['photo']}.jpg")
    assert len(stored.getexif()) == 0                                         # no GPS, no camera
    ev = world.create_event({"title": "Gym bag", "place": ids["bag"], "items": [it["Wallet"]],
                             "photo": draft["photo"], "at": draft["taken_at"]})
    s = next(x for x in world.sightings(it["Wallet"]) if x.get("event") == ev["id"])
    assert ev["moves"][0]["from"] is None                                     # back-dated: before any sighting
    assert world.store.item(it["Wallet"])["last_seen"]["location"] == ids["shelf"]   # the newer sighting wins
    assert ev["source"] == "photo" and s["source"] == "photo" and s["photo"] == draft["photo"]
    assert s["seen_at"] == "2026-09-28T07:45:00+05:30" and s["event"] == ev["id"]
    assert world.event_photo(jpeg(offset=None))["taken_at"].startswith("2026-09-28T07:45:00")


@pytest.mark.scenario("SC-021-05")
def test_event_photo_api(client):
    res = client.post("/api/events/photo", files={"file": ("p.jpg", jpeg(), "image/jpeg")})
    assert res.status_code == 201 and res.json()["taken_at"].startswith("2026-09-28")
    assert [r["name"] for r in res.json()["suggestions"]["routines"]]
    bad = client.post("/api/events/photo", files={"file": ("p.txt", b"not a photo", "text/plain")})
    assert bad.status_code == 415


@pytest.mark.scenario("SC-021-06")
def test_typed_events(sample):
    gym = sample.quick("going to the gym")
    assert gym["intent"] == "event" and gym["routine"]["name"] == "Gym" and gym["ready"]
    office = sample.quick("off to the office with wallet and house keys")
    # spec 032: "with …" adds to a matched routine (Office by car already takes the wallet and the keys)
    assert office["place"]["id"] == "office" and office["routine"]["id"] == "office-by-car"
    assert {"wallet", "house-keys"} <= set(office["item_ids"]) and len(office["item_ids"]) == 5
    errand = sample.quick("off to the office with screwdriver set")
    assert errand["item_ids"][-1] == "screwdriver-set" and errand["moves"][-1] == {"item": "screwdriver-set", "to": "office"}
    done = sample.quick("going to the gym", apply=True)
    ev = sample.store.event(done["event"]["id"])
    assert ev["source"] == "typed" and ev["routine"] == "gym" and ev["title"] == "Going to the gym"
    back = sample.quick("back from the gym")
    assert back["intent"] == "return" and back["event"]["id"] == ev["id"]
    applied = sample.quick("back from the gym", apply=True)
    assert sample.store.event(applied["event"]["id"])["returns"] == ev["id"]
    nowhere = sample.quick("went to the moon with wallet")
    assert not nowhere["ready"] and "Say where" in nowhere["problems"][0]


@pytest.mark.scenario("SC-021-06")
def test_typed_events_api(client):
    res = client.post("/api/quick", json={"text": "off to tennis", "apply": True})
    assert res.status_code == 200 and res.json()["applied"] and res.json()["event"]["title"] == "Off to tennis"
    ev = client.get(f"/api/events/{res.json()['event']['id']}").json()
    assert ev["routine_name"] == "Tennis" and all(m["blob"] for m in ev["moves"])


@pytest.mark.scenario("SC-021-07")
def test_events_survive_a_rebuild_and_name_their_blobs(sample):
    ev = sample.events(1)[0]
    detail = sample.event_detail(ev["id"])
    for m in detail["moves"]:
        assert m["blob"] == git(sample, "rev-parse", f"{detail['commit']}:items/{m['item']}.yaml").strip()
    assert detail["commit_view"]["kind"] == "event"
    before = sample.store.snapshot()
    sample.rebuild()
    after = sample.store.snapshot()
    assert after == before and after["events"] and after["routines"]


@pytest.mark.scenario("SC-021-08")
def test_suggestions_rank_the_routine_you_usually_run_now(home):
    world, ids, it = home
    gym = world.create_routine({"name": "Gym", "place": ids["bag"], "items": [{"item": it["Wallet"]}]})["id"]
    world.create_routine({"name": "Office", "place": ids["office"], "items": [{"item": it["Laptop"]}]})
    t = now().replace(hour=18, minute=0, second=0) - timedelta(days=7)
    if t > now():
        t -= timedelta(days=7)
    for weeks in (1, 2):    # on earlier days: a run today isn't a habit yet (SC-032-19)
        world.run_routine(gym, {"at": iso(t - timedelta(weeks=weeks))})
    s = world.event_suggestions(iso(t + timedelta(minutes=30)))
    assert s["routines"][0] == {"id": gym, "name": "Gym", "usual": 2, "around": "18:00"}       # around: spec 032
    assert s["items"][0]["id"] == it["Wallet"]


def test_event_api_round_trip(client):
    world = client.app.state.world
    body = {"title": "Errand", "kind": "errand", "place": "car", "items": ["wallet", "umbrella"], "save_routine": True}
    res = client.post("/api/events", json=body)
    assert res.status_code == 201 and res.json()["routine_created"] in world.routines
    eid = res.json()["id"]
    assert client.get("/api/events").json()[0]["id"] == eid
    assert client.post(f"/api/events/{eid}/return").status_code == 201
    assert client.post(f"/api/events/{eid}/return").json()["error"] == "already_returned"
    assert client.get("/api/routines").status_code == 200
