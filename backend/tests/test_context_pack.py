"""Spec 046: the assistant pack. Patterns from history, one file an AI chat can use without lastseen running, and its
journal coming back as previewed, attributed commits."""
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from lastseen import patterns
from lastseen.context import entry_ref, parse_journal, render_markdown
from lastseen.errors import DomainError
from lastseen.seed import seed
from lastseen.service import World
from lastseen.util import now

from .conftest import app_client, git
from lastseen.api import create_app

sc = pytest.mark.scenario
TZ = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture(scope="session")
def rhythm_template(tmp_path_factory):
    """The dashboard's sample: four weeks of a steady week (spec 047)."""
    root = tmp_path_factory.mktemp("rhythm-template")
    world = World(root)
    seed(world, rhythm=True)
    world.store.conn.close()
    return root


@pytest.fixture
def rhythm(tmp_path, rhythm_template) -> World:
    dst = tmp_path / "rhythm"
    shutil.copytree(rhythm_template, dst)
    return World(dst)


# ── pure patterns on a made-up month ──────────────────────────────────────────
PLACES = {"home": {"name": "Home", "kind": "home", "parent": None},
          "hall": {"name": "Hall", "kind": "room", "parent": "home"},
          "bowl": {"name": "Key bowl", "kind": "spot", "parent": "hall"},
          "kitchen": {"name": "Kitchen", "kind": "room", "parent": "home"},
          "gym": {"name": "Gym", "kind": "virtual", "parent": "home", "phrase": "At the gym"},
          "bag": {"name": "Bag", "kind": "virtual", "parent": "home", "phrase": "In your bag"},
          "elsewhere": {"name": "Elsewhere", "kind": "virtual", "parent": "home", "phrase": "Somewhere else"}}


def month(days=28, gym_days=(0, 2, 4)):
    """Gym on Mon, Wed, Fri at 18:15 with the bottle and the shoes; back at 19:45, the bottle to the kitchen."""
    start = datetime(2026, 9, 7, tzinfo=TZ)          # a Monday
    sightings, events = [], []
    for d in range(days):
        day = start + timedelta(days=d)
        if day.weekday() in gym_days:
            out, back = day.replace(hour=18, minute=15), day.replace(hour=19, minute=45)
            eid, rid = f"e{d}", f"r{d}"
            events.append({"id": eid, "at": out.isoformat(), "title": "Gym", "kind": "sport", "place": "gym",
                           "routine": "gym", "moves": [{"item": "bottle", "to": "gym"}, {"item": "shoes", "to": "gym"}]})
            events.append({"id": rid, "at": back.isoformat(), "title": "Back from Gym", "kind": "sport", "place": None,
                           "returns": eid, "moves": [{"item": "bottle", "to": "kitchen"}, {"item": "shoes", "to": "hall"}]})
            for item, there, home_ in (("bottle", "gym", "kitchen"), ("shoes", "gym", "hall")):
                sightings.append({"item": item, "location": there, "seen_at": out.isoformat(), "commit": f"c{eid}"})
                sightings.append({"item": item, "location": home_, "seen_at": back.isoformat(), "commit": f"c{rid}"})
        sightings.append({"item": "keys", "location": "bowl", "seen_at": day.replace(hour=19).isoformat(),
                          "commit": f"k{d}"})
    items = [{"id": i, "name": n} for i, n in (("bottle", "Water bottle"), ("shoes", "Running shoes"), ("keys", "Keys"))]
    return patterns.History(items=items, places=PLACES, phrases={k: v.get("phrase") or v["name"] for k, v in PLACES.items()},
                            sightings=sightings, events=events, routines={"gym": {"name": "Gym", "kind": "sport"}},
                            now=start + timedelta(days=days - 1, hours=21), tz=TZ)


@sc("SC-046-01")
def test_patterns_find_the_week_and_what_each_activity_takes():
    found = patterns.analyse(month())
    (gym,) = found["activities"]
    assert (gym["name"], gym["runs"], gym["usual_days"], gym["usual_time"]) == ("Gym", 12, ["Mon", "Wed", "Fri"], "18:15")
    assert gym["typical_minutes"] == 90 and gym["place"] == "gym"
    assert {(t["item"], t["n"], t["of"]) for t in gym["takes"]} == {("bottle", 12, 12), ("shoes", 12, 12)}
    assert [r["activity"] for r in found["week"]["Mon"]] == ["Gym"] and found["week"]["Tue"] == []
    assert found["week"]["Wed"][0] | {} == {"activity": "Gym", "key": "routine:gym", "n": 4, "of": 4, "p": 1.0,
                                            "time": "18:15"}
    bottle = found["things"]["bottle"]
    assert bottle["after_trips"] == {"place": "kitchen", "n": 12, "of": 12}
    assert bottle["goes_on"][0]["activity"] == "Gym" and bottle["away_days"] == ["Mon", "Wed", "Fri"]
    assert [m["item"] for m in bottle["moves_with"]] == ["shoes"]
    texts = [r["text"] for r in found["rules"]]
    assert "On Mondays you usually do Gym (4 of 4 Mondays), around 18:15." in texts
    assert "For Gym you take Water bottle and Running shoes (12 of 12 times each)." in texts
    assert "Back from being out: Water bottle → Kitchen (12 of 12 times)." in texts


@sc("SC-046-02")
def test_once_is_not_a_habit():
    h = month(days=6, gym_days=(0,))                      # one gym visit, one Monday
    found = patterns.analyse(h)
    assert found["activities"][0]["usual_days"] == [] and found["week"]["Mon"] == []
    assert found["things"]["bottle"]["after_trips"] is None and found["things"]["bottle"]["usual"] == []
    assert not any(r["kind"] == "weekday_activity" for r in found["rules"])
    keys = found["things"]["keys"]
    assert keys["usual"] == [{"place": "bowl", "n": 6, "of": 6, "share": 1.0}]


@sc("SC-046-03")
def test_coverage_says_when_patterns_are_ready():
    short = patterns.coverage(month(days=4))
    assert (short["ready"], short["span_days"], short["days_to_go"]) == (False, 4, 3)
    assert "about 3 more days" in short["summary"]
    long = patterns.coverage(month())
    assert long["ready"] and long["span_days"] == 28 and "Enough for patterns" in long["summary"]
    few = patterns.coverage(month(gym_days=(0,)))                    # four Mondays: ready, but few outings
    assert few["ready"] and "needs more outings" in few["summary"]
    assert "needs more outings" not in long["summary"]
    empty = patterns.coverage(patterns.History(items=[], places=PLACES, phrases={}, sightings=[], events=[]))
    assert empty["ready"] is False and empty["first"] is None


# ── the pack ───────────────────────────────────────────────────────────────────
@sc("SC-046-04")
def test_the_pack_has_every_thing_once_and_nothing_private(rhythm):
    rhythm.archive_item("screwdriver-set")
    pack = rhythm.context_pack()
    ids = [t["id"] for t in pack["things"]]
    assert len(ids) == len(set(ids)) == len(rhythm.store.items()) and "screwdriver-set" not in ids
    bottle = next(t for t in pack["things"] if t["id"] == "water-bottle")
    assert bottle["now"]["status"] == "seen" and 0 < bottle["now"]["sure"] <= 1
    assert bottle["goes_on"] and bottle["goes_on"][0]["activity"] in ("Gym", "Tennis")
    gym = next(a for a in pack["patterns"]["activities"] if a["name"] == "Gym")
    assert gym["usual_days"] == ["Mon", "Wed", "Fri"] and {"Water bottle", "Running shoes"} <= {t["name"] for t in gym["takes"]}
    assert pack["coverage"]["ready"] and (pack["format"], pack["version"]) == ("lastseen.context", 1)
    text = json.dumps(pack)
    for secret in ("geometry", "\"photo\"", "price", "\"x\":", "blob"):
        assert secret not in text, secret


@sc("SC-046-04")
def test_people_can_be_initials_or_left_out(rhythm):
    friend = rhythm.lend({"item": "power-bank", "person": "Sam Rivers"})
    assert friend["commit"]
    named = rhythm.context_pack()
    assert "Sam Rivers" in json.dumps(named)
    for people, shown in (("initials", "S.R."), ("hide", "someone (1)")):
        pack = rhythm.context_pack(people=people)
        text = json.dumps(pack)
        assert "Sam" not in text and "Rivers" not in text, people
        bank = next(t for t in pack["things"] if t["id"] == "power-bank")
        assert bank["loan"]["person"] == shown and bank["now"]["place"] == f"With {shown}"
        assert pack["places"]["people"] == [shown]
    rhythm.update_item("passport", {"notes": "renewal due 2031"})
    assert next(t for t in rhythm.context_pack()["things"] if t["id"] == "passport")["notes"] == "renewal due 2031"
    assert all(t["notes"] is None for t in rhythm.context_pack(notes=False)["things"])


@sc("SC-046-05")
def test_the_markdown_file_reads_in_order_and_ends_with_the_journal(rhythm, tmp_path):
    md = render_markdown(rhythm.context_pack())
    heads = [l for l in md.splitlines() if l.startswith("## ")]
    assert heads == ["## Instructions for the assistant", "## Things", "## Places", "## Reminders", "## Lists & Routines",
                     "## My week", "## Activities", "## Recent changes (already in the snapshot)", "## Journal"]
    assert "- **Water bottle**" in md and "Gym ~18:" in md and "put <thing> in <place>" in md
    # nothing in it looks like a journal line except under ## Journal, so importing the file adds nothing
    assert parse_journal(md) == []


@sc("SC-046-05")
def test_the_api_serves_both_files(tmp_path, rhythm_template):
    dst = tmp_path / "api"
    shutil.copytree(rhythm_template, dst)
    client = app_client(create_app(dst, web_dist=tmp_path / "no-dist"))
    md = client.get("/api/context?format=md&download=1")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert md.headers["content-disposition"] == 'attachment; filename="LASTSEEN.md"'
    js = client.get("/api/context?people=initials").json()
    assert js["options"] == {"days": 90, "people": "initials", "notes": True}
    assert client.get("/api/context?people=everyone").status_code == 422
    assert client.get("/api/patterns?days=3").json()["error"] == "validation_error"
    assert client.get("/api/patterns").json()["coverage"]["ready"]
    setup = client.get("/api/context/setup").json()
    assert "LASTSEEN.md" in setup["project_prompt"] and setup["version"] == 1


# ── the journal ────────────────────────────────────────────────────────────────
@sc("SC-046-06")
def test_journal_lines_are_found_in_a_file_a_pack_or_plain_text():
    md = ("# x\n## Recent changes\n- 2026-10-01 10:00 · put passport in the bag\n## Journal\nsome words\n"
          "- 2026-10-04 08:10 · put water bottle in the car\n* 2026-10-04 8:12 | keys not in the bag\n"
          "`2026-10-04 09:00+05:30 — back home`\n- 2026-13-40 10:00 · nonsense\n")
    rows = parse_journal(md)
    assert [r["text"] for r in rows] == ["put water bottle in the car", "keys not in the bag", "back home", "nonsense"]
    assert rows[1]["at"].hour == 8 and rows[1]["at"].minute == 12
    assert rows[2]["at"].utcoffset() == timedelta(hours=5, minutes=30)
    assert rows[3]["problem"] and rows[0]["problem"] is None
    js = json.dumps({"format": "lastseen.context", "journal": [{"at": "2026-10-04T08:10:00+05:30", "text": "used keys"}]})
    assert parse_journal(js)[0]["text"] == "used keys"
    assert [r["text"] for r in parse_journal("- 2026-10-04 08:10 · used keys")] == ["used keys"]
    with pytest.raises(DomainError):
        parse_journal("{not json")
    a = datetime(2026, 10, 4, 8, 10, 33, tzinfo=TZ)
    assert entry_ref(a, "Used  Keys") == entry_ref(a.replace(second=0), "used keys")


def _lines(*rows):
    return "## Journal\n" + "\n".join(f"- {t:%Y-%m-%d %H:%M} · {text}" for t, text in rows) + "\n"


@sc("SC-046-07")
def test_a_preview_writes_nothing_and_says_what_each_line_would_do(sample):
    t = now() - timedelta(hours=3)
    text = _lines((t, "put water bottle in the car"), (t + timedelta(minutes=1), "can't find my passport"),
                  (t + timedelta(minutes=2), "put unicorn in the car"), (t + timedelta(days=2), "used keys"))
    head = sample.repo.head()
    p = sample.journal_preview(text)
    assert [r["status"] for r in p["entries"]] == ["ready", "info", "problem", "problem"]
    assert p["entries"][0]["summary"] == "Water bottle → In the car"
    assert "future" in p["entries"][3]["problems"][0]
    assert (p["ready"], p["problem"], p["info"]) == (1, 2, 1) and sample.repo.head() == head
    with pytest.raises(DomainError) as err:
        sample.journal_preview("nothing here")
    assert err.value.code == "no_journal"


@sc("SC-046-08")
def test_applying_makes_one_attributed_commit_per_line_at_its_time(sample):
    # Recent, so the journal is newer than what the sample home did today. Two hours back wasn't, at some times of day.
    t = (now() - timedelta(minutes=6)).replace(second=0)
    text = _lines((t, "put water bottle in the car"), (t + timedelta(minutes=5), "used steve madden watch"))
    before = int(git(sample, "rev-list", "--count", "HEAD"))
    out = sample.journal_apply(text)
    assert out["count"] == 2 and out["stopped"] is None
    assert int(git(sample, "rev-list", "--count", "HEAD")) == before + 2
    first = out["applied"][0]
    msg = git(sample, "log", "-1", "--format=%B", first["commit"])
    assert f"Via: journal {first['ref']}" in msg
    assert git(sample, "log", "-1", "--format=%cI", first["commit"]).startswith(t.strftime("%Y-%m-%dT%H:%M"))
    assert sample.store.commit(first["commit"])["via"] == f"journal {first['ref']}"
    bottle = sample.store.item("water-bottle")["last_seen"]
    assert bottle["location"] == "car"
    # the same journal again changes nothing; the rebuild agrees with the projection
    again = sample.journal_preview(text)
    assert [r["status"] for r in again["entries"]] == ["done", "done"]
    with pytest.raises(DomainError) as err:
        sample.journal_apply(text)
    assert err.value.code == "nothing_to_import"
    snap = sample.store.snapshot()
    sample.rebuild()
    assert sample.store.snapshot() == snap


@sc("SC-046-09")
def test_not_in_is_a_check_never_a_sighting(sample):
    # "keys" means the ones seen last. The sample sees them at 07:50 today, which the seed skips before 07:50.
    sample.record_sighting({"item": "house-keys", "location": "hall-entry-table-key-bowl"})
    parsed = sample.quick_parse("keys not in the bag")
    assert (parsed["intent"], parsed["item_ids"], parsed["place"]["id"]) == ("check", ["house-keys"], "bag")
    assert parsed["summary"] == "House keys: not in your bag"
    last = sample.store.item("house-keys")["last_seen"]
    out = sample.quick("house keys aren't in the bag", apply=True)
    assert out["applied"] and sample.store.item("house-keys")["last_seen"] == last
    assert sample.store.checks_for("house-keys")[-1]["location"] == "bag"
    assert sample.quick_parse("keys not in the volcano")["problems"]


@sc("SC-046-10")
def test_an_outing_and_its_way_back_import_together(sample):
    t = (now() - timedelta(hours=4)).replace(second=0)
    text = _lines((t, "going to the gym"), (t + timedelta(minutes=90), "back from the gym"))
    p = sample.journal_preview(text)
    assert [r["status"] for r in p["entries"]] == ["ready", "ready"]
    assert p["entries"][1]["summary"].startswith("Back from the outing above")
    out = sample.journal_apply(text)
    assert out["count"] == 2
    ev = sample.store.event(sample.store.commit(out["applied"][0]["commit"])["event"])
    back = sample.store.event(sample.store.commit(out["applied"][1]["commit"])["event"])
    assert back["returns"] == ev["id"] and ev["routine"] == "gym"


@sc("SC-046-11")
def test_journal_api_needs_the_app_header_and_imports(client):
    t = (now() - timedelta(hours=1)).replace(second=0)
    body = {"text": _lines((t, "put water bottle in the car"))}
    raw = client.app.state.world
    from fastapi.testclient import TestClient
    bare = TestClient(client.app, base_url="http://127.0.0.1")
    assert bare.post("/api/context/journal/apply", json=body).status_code == 403
    pre = client.post("/api/context/journal/preview", json=body).json()
    ref = pre["entries"][0]["ref"]
    done = client.post("/api/context/journal/apply", json=body | {"refs": [ref]})
    assert done.status_code == 201 and done.json()["count"] == 1
    assert client.post("/api/context/journal/apply", json=body | {"refs": ["nothex"]}).status_code == 422
    assert raw.store.item("water-bottle")["last_seen"]["location"] == "car"
