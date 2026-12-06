"""Spec 016: the usage tracker and quick (typed) logging."""
import json
from datetime import date, timedelta

import pytest

from .conftest import build_room, git
from lastseen.errors import DomainError
from lastseen.usage import streak, window
from lastseen.util import now


def items(world, *names):
    return [world.create_item({"name": n})["id"] for n in names]


@pytest.mark.scenario("SC-016-01")
def test_logging_uses_is_one_commit(world):
    watch, pods = items(world, "Steve Madden watch", "AirPods Pro")
    before = int(git(world, "rev-list", "--count", "HEAD"))
    out = world.record_uses({"items": [watch, pods, watch]})
    assert out["count"] == 2                                              # duplicates collapse
    assert int(git(world, "rev-list", "--count", "HEAD")) == before + 1
    assert git(world, "log", "-1", "--format=%s").strip() == "used: Steve Madden watch, AirPods Pro"
    day = now()
    lines = (world.repo.root / f"uses/{day:%Y/%m/%d}.jsonl").read_text().splitlines()
    recs = [json.loads(l) for l in lines]
    assert [r["item"] for r in recs] == [watch, pods]
    assert all(r["source"] == "click" and r["id"].startswith("u_") for r in recs)


@pytest.mark.scenario("SC-016-02")
def test_undo_appends_a_retraction(world):
    (watch,) = items(world, "Steve Madden watch")
    use = world.record_uses({"items": [watch]})["uses"][0]
    path = world.repo.root / f"uses/{now():%Y/%m/%d}.jsonl"
    world.retract_use(use["id"])
    recs = [json.loads(l) for l in path.read_text().splitlines()]
    assert recs[0]["id"] == use["id"]                                     # the original line stays
    assert recs[1]["retracts"] == use["id"]
    assert world.today()["total"] == 0
    assert git(world, "log", "-1", "--format=%s").strip() == "undo use: Steve Madden watch"
    with pytest.raises(DomainError) as err:
        world.retract_use(use["id"])
    assert err.value.status == 409


@pytest.mark.scenario("SC-016-03")
@pytest.mark.parametrize("body,status", [
    ({"items": []}, 422),
    ({"items": ["no-such-thing"]}, 404),
    ({"items": ["passport"], "source": "telepathy"}, 422),
    ({"items": ["passport"], "used_at": "2099-01-01T08:00:00+00:00"}, 422),
])
def test_use_validation(client, body, status):
    head = client.get("/api/health").json()["head"]
    res = client.post("/api/uses", json=body)
    assert res.status_code == status
    assert client.get("/api/health").json()["head"] == head


@pytest.mark.scenario("SC-016-04")
def test_today_groups_uses_and_suggests_habits(world):
    watch, pods, glasses, charger = items(world, "Watch", "AirPods", "Glasses", "Charger")
    t = now()
    same_weekday = t - timedelta(days=7)
    world.record_uses({"items": [glasses], "used_at": (t - timedelta(days=1)).isoformat()})
    world.record_uses({"items": [charger], "used_at": (t - timedelta(days=2)).isoformat()})
    world.record_uses({"items": [charger], "used_at": (t - timedelta(days=3)).isoformat()})
    world.record_uses({"items": [pods], "used_at": same_weekday.isoformat()})      # counts double
    world.record_uses({"items": [pods], "used_at": (same_weekday - timedelta(days=7)).isoformat()})
    world.record_uses({"items": [watch]})
    world.record_uses({"items": [watch]})
    today = world.today()
    assert [(u["item"]["name"], u["count"]) for u in today["used"]] == [("Watch", 2)]
    assert [s["name"] for s in today["suggestions"]] == ["AirPods", "Charger", "Glasses"]
    assert today["suggestions"][0]["habit"] == 4


@pytest.mark.scenario("SC-016-05")
def test_windows():
    thu = date(2026, 10, 1)
    assert window("week", thu) == (date(2026, 9, 28), date(2026, 10, 4))
    assert window("month", date(2026, 2, 14)) == (date(2026, 2, 1), date(2026, 2, 28))
    assert window("month", date(2028, 2, 14)) == (date(2028, 2, 1), date(2028, 2, 29))
    assert window("month", date(2026, 12, 3)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert window("30d", thu) == (date(2026, 9, 2), thu)
    assert window("7d", thu) == (date(2026, 9, 25), thu)
    with pytest.raises(DomainError):
        window("fortnight", thu)


@pytest.mark.scenario("SC-016-05")
def test_usage_report_aligns_days(world):
    watch, pods = items(world, "Watch", "AirPods")
    t = now()
    world.record_uses({"items": [watch, pods], "used_at": (t - timedelta(days=1)).isoformat()})
    world.record_uses({"items": [watch]})
    rep = world.usage("7d")
    assert len(rep["days"]) == 7 and rep["days"][-1] == t.date().isoformat()
    assert rep["per_day"][-2:] == [2, 1] and rep["total"] == 3 and rep["active_days"] == 2
    top = rep["items"][0]
    assert top["item"]["name"] == "Watch" and top["count"] == 2 and top["days_used"] == 2
    assert top["per_day"][-2:] == [1, 1]


@pytest.mark.scenario("SC-016-06")
def test_idle_items(world):
    old, fresh, never = items(world, "Old thing", "Fresh thing", "Never used")
    t = now()
    world.record_uses({"items": [old], "used_at": (t - timedelta(days=45)).isoformat()})
    world.record_uses({"items": [fresh]})
    idle = world.usage("week")["idle"]
    assert [i["name"] for i in idle] == ["Never used", "Old thing"]


@pytest.mark.scenario("SC-016-07")
def test_item_usage_calendar_streak_and_cost(world):
    (watch,) = [world.create_item({"name": "Watch", "purchase": {"price": 120, "currency": "EUR"}})["id"]]
    t = now()
    for days in (0, 1, 2, 5):
        world.record_uses({"items": [watch], "used_at": (t - timedelta(days=days, minutes=1)).isoformat()})
    u = world.item_usage(watch, days=14)
    assert len(u["calendar"]) == 14 and u["calendar"][-1]["count"] == 1
    assert u["total"] == 4 and u["days_used"] == 4 and u["streak"] == 3
    assert u["cost_per_use"] == 30.0 and u["currency"] == "EUR"
    assert streak({"2026-09-29", "2026-09-30"}, date(2026, 10, 1)) == 2      # today not yet used
    assert streak(set(), date(2026, 10, 1)) == 0


@pytest.mark.scenario("SC-016-08")
def test_quick_used_preview_then_apply(sample):
    head = sample.repo.head()
    preview = sample.quick("used watch and airpods")
    assert preview["intent"] == "used" and preview["ready"] and not preview["applied"]
    assert preview["item_ids"] == ["steve-madden-watch", "airpods-pro"]
    assert sample.repo.head() == head                                     # a preview writes nothing
    done = sample.quick("used watch and airpods", apply=True)
    assert done["applied"] and done["commit"]
    used = {u["item"]["id"]: u for u in sample.today()["used"]}
    assert "typed" in {u["source"] for u in used["airpods-pro"]["uses"]}


@pytest.mark.scenario("SC-016-09")
@pytest.mark.parametrize("text,item,place", [
    ("house keys in the key bowl", "house-keys", "hall-entry-table-key-bowl"),
    ("put the passport in my bag", "passport", "bag"),
    ("charger on the desk top shelf", None, "room-1-desk-top-shelf"),
    ("left sunglasses in the car", "sunglasses", "car"),
])
def test_quick_places(sample, text, item, place):
    parsed = sample.quick_parse(text)
    assert parsed["intent"] == "seen" and parsed["place"]["id"] == place
    if item:
        assert parsed["item_ids"] == [item]


@pytest.mark.scenario("SC-016-09")
def test_quick_place_applies_a_sighting(sample):
    sample.quick("put the passport in my bag", apply=True)
    assert sample.item_detail("passport")["last_seen"]["location"] == "bag"


@pytest.mark.scenario("SC-016-10")
def test_quick_refuses_what_it_did_not_understand(client):
    head = client.get("/api/health").json()["head"]
    body = client.post("/api/quick", json={"text": "used the flux capacitor"}).json()
    assert body["ready"] is False and "flux capacitor" in " ".join(body["problems"])
    res = client.post("/api/quick", json={"text": "used the flux capacitor", "apply": True})
    assert res.status_code == 422 and res.json()["error"] == "not_understood"
    res = client.post("/api/quick", json={"text": "passport on"})
    assert client.get("/api/health").json()["head"] == head


@pytest.mark.scenario("SC-016-11")
def test_quick_wore_and_washed(sample):
    wore = sample.quick_parse("wore office blue")
    assert wore["intent"] == "wore" and wore["outfit"]["id"] == "office-blue"
    washed = sample.quick_parse("washed jeans and white tee")
    assert washed["intent"] == "washed" and washed["item_ids"] == ["blue-jeans", "white-tee"]
    sample.quick("wore office blue", apply=True)
    worn = sample.today()
    assert "office-blue" in [o["id"] for o in worn["outfits"]]


@pytest.mark.scenario("SC-016-12")
def test_rebuild_keeps_uses_and_retractions(world):
    watch, pods = items(world, "Watch", "AirPods")
    a = world.record_uses({"items": [watch, pods]})
    world.retract_use(a["uses"][1]["id"])
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    assert [u["item"]["id"] for u in world.today()["used"]] == [watch]


@pytest.mark.scenario("SC-016-01")
def test_uses_api_round_trip(client):
    res = client.post("/api/uses", json={"items": ["passport"]})
    assert res.status_code == 201
    uid = res.json()["uses"][0]["id"]
    assert client.get("/api/items/passport/usage").json()["total"] >= 1
    assert client.delete(f"/api/uses/{uid}").status_code == 200
    assert client.delete(f"/api/uses/{uid}").json()["error"] == "already_undone"
    assert client.get("/api/usage?period=month").status_code == 200
    assert client.get("/api/usage?period=decade").status_code == 422


@pytest.mark.scenario("SC-016-13")
def test_a_recent_use_means_it_is_not_stale(world):
    ids = build_room(world)
    t = now()
    watch = world.create_item({"name": "Watch"})["id"]
    world.record_sighting({"item": watch, "location": ids["shelf"], "seen_at": (t - timedelta(days=20)).isoformat()})
    assert [i["id"] for i in world.organise()["stale"]] == [watch]
    world.record_uses({"items": [watch], "used_at": (t - timedelta(days=2)).isoformat()})
    assert world.organise()["stale"] == [] and world.summary()["stale"] == 0


@pytest.mark.scenario("SC-016-14")
def test_unused_queue_for_things_you_track_use_of(world):
    t = now()
    old = world.create_item({"name": "Juicer"})["id"]
    tee = world.create_item({"name": "White tee"})["id"]
    world.create_item({"name": "Passport"})
    world.record_uses({"items": [old], "used_at": (t - timedelta(days=90)).isoformat()})
    unused = world.organise()["unused"]
    assert [u["id"] for u in unused] == [tee, old]          # never-worn clothes first, then oldest use
    assert unused[1]["last_used"][:10] == (t - timedelta(days=90)).date().isoformat()
