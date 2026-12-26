"""Spec 039: the contents and value report, now and as of a past day (ADR-0023)."""
import csv
import io
import json
from datetime import timedelta

import pytest

from lastseen.agent_tools import AGENT_TOOLS, execute_tool
from lastseen.backup import referenced_blobs
from lastseen.cli import main
from lastseen.errors import DomainError
from lastseen.util import now

from .conftest import git

sc = pytest.mark.scenario


def day(ago: int = 0) -> str:
    return (now().astimezone() - timedelta(days=ago)).date().isoformat()


def rows(rep: dict) -> dict[str, dict]:
    return {r["name"]: r | {"group": g["name"]} for g in rep["groups"] for r in g["rows"]}


@pytest.fixture
def home(world):
    """A home set up 10 days ago: a camera and a lamp in Room 1, a kettle in the Kitchen."""
    then = now() - timedelta(days=10)
    ids = {}
    ids["room"] = world.create_location({"name": "Room 1", "kind": "room"}, then)["id"]
    ids["desk"] = world.create_location({"name": "Desk", "kind": "zone", "parent": ids["room"]}, then)["id"]
    ids["kitchen"] = world.create_location({"name": "Kitchen", "kind": "room"}, then)["id"]
    for name, place, purchase in (("Camera", "desk", {"price": 900, "currency": "EUR", "serial": "C-1"}),
                                  ("Lamp", "room", {"price": 2500, "currency": "INR"}), ("Kettle", "kitchen", None)):
        ids[name] = world.create_item({"name": name, "location": ids[place], "purchase": purchase,
                                       "seen_at": then.isoformat()}, then)["id"]
    return world, ids


@sc("SC-039-01")
def test_totals_per_group_and_currency(home):
    world, _ = home
    rep = world.contents_report()
    assert rep["currency_totals"] == {"INR": 2500.0, "EUR": 900.0}
    assert (rep["count"], rep["priced"], rep["unpriced"]) == (3, 2, 1)
    room, kitchen = sorted(rep["groups"], key=lambda g: g["name"], reverse=True)
    assert room["name"] == "Room 1" and room["totals"] == {"INR": 2500.0, "EUR": 900.0}
    assert kitchen["totals"] == {} and kitchen["rows"][0]["price"] is None
    assert rows(rep)["Camera"]["place"] == "Desk"
    by_cat = world.contents_report(by="category")
    assert sum(g["count"] for g in by_cat["groups"]) == 3 and by_cat["currency_totals"] == rep["currency_totals"]
    with pytest.raises(DomainError):
        world.contents_report(by="colour")


@sc("SC-039-02")
def test_a_past_day_is_what_was_there_then(home):
    world, ids = home
    later = now() - timedelta(days=2)
    world.record_sighting({"item": ids["Camera"], "location": ids["kitchen"], "seen_at": later.isoformat()}, later)
    world.update_item(ids["Camera"], {"name": "Old camera", "purchase": {"price": 100, "currency": "EUR"}})
    world.update_location(ids["room"], {"name": "Study"})
    world.archive_item(ids["Lamp"])
    past = world.contents_report(day(5))
    then = rows(past)
    assert past["today"] is False and set(then) == {"Camera", "Lamp", "Kettle"}
    assert (then["Camera"]["price"], then["Camera"]["room"], then["Camera"]["place"]) == (900, "Room 1", "Desk")
    today = rows(world.contents_report())
    assert set(today) == {"Old camera", "Kettle"} and today["Old camera"]["room"] == "Kitchen"
    assert git(world, "cat-file", "-t", past["commit"]).strip() == "commit"


@sc("SC-039-03")
def test_an_undone_sighting_never_happened(home):
    world, ids = home
    moved = now() - timedelta(hours=23)
    out = world.record_sighting({"item": ids["Kettle"], "location": ids["desk"], "seen_at": moved.isoformat()}, moved)
    assert rows(world.contents_report(moved.astimezone().date().isoformat()))["Kettle"]["room"] == "Room 1"
    world.undo_commit(out["commit"])
    for d in {moved.astimezone().date().isoformat(), day()}:
        assert rows(world.contents_report(d))["Kettle"]["room"] == "Kitchen"


@sc("SC-039-04")
def test_days_that_cant_be(world, client):
    for bad in (day(-1), "last week", "2026-13-01"):
        r = client.get("/api/report/contents", params={"as_of": bad})
        assert r.status_code == 422 and r.json()["error"] == "validation_error"
    r = client.get("/api/report/contents", params={"as_of": "2001-01-01"})
    assert r.status_code == 404 and r.json()["error"] == "nothing_recorded" and r.json()["first_day"] > "2001-01-01"


@sc("SC-039-05")
def test_yours_only(home):
    world, ids = home
    car = world.create_location({"name": "Car", "kind": "virtual"})["id"]
    world.record_sighting({"item": ids["Lamp"], "location": car})
    world.lend({"item": ids["Camera"], "person": "Sam", "direction": "out"})
    world.create_item({"name": "Never placed"})
    tent = world.create_item({"name": "Tent", "location": ids["room"]})["id"]
    world.lend({"item": tent, "person": "Priya", "direction": "in"})
    world.archive_item(ids["Kettle"])
    rep = world.contents_report()
    assert {n: r["group"] for n, r in rows(rep).items()} == {
        "Lamp": "Away from home", "Camera": "Lent out", "Never placed": "No place yet"}
    assert rep["left_out"] == {"borrowed": 1} and "Sam" not in json.dumps(rep)
    assert [g["name"] for g in rep["groups"]] == ["Away from home", "Lent out", "No place yet"]


@sc("SC-039-06")
def test_a_receipt_is_kept(client):
    from PIL import Image
    w = client.app.state.world
    buf = io.BytesIO()
    Image.new("RGB", (80, 120), "white").save(buf, "JPEG")
    sha = client.post("/api/photos", files={"file": ("receipt.jpg", buf.getvalue(), "image/jpeg")}).json()["sha"]
    iid = next(i["id"] for i in w.store.items() if (i.get("purchase") or {}).get("price"))
    before = w.store.item(iid)["purchase"]
    r = client.patch(f"/api/items/{iid}", json={"purchase": {**before, "receipt_ref": sha}})
    assert r.status_code == 200, r.text
    assert w.store.item(iid)["purchase"] == {**before, "receipt_ref": sha}
    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap
    assert sha in referenced_blobs(w.repo.root)
    assert sha not in {o["sha"] for o in w.prune_orphan_blobs(dry_run=True)["orphans"]}
    assert rows(w.contents_report())[w.store.item(iid)["name"]]["receipt_ref"] == sha
    bad = client.patch(f"/api/items/{iid}", json={"purchase": {**before, "receipt_ref": "0" * 64}})
    assert bad.status_code == 422 and bad.json()["error"] == "unknown_photo"


@sc("SC-039-07")
def test_csv_and_command_line(home, capsys):
    world, ids = home
    world.update_item(ids["Kettle"], {"name": "=2+3"})
    text = world.contents_csv()
    table = list(csv.DictReader(io.StringIO(text)))
    assert len(table) == 3 and {r["id"] for r in table} == {ids["Camera"], ids["Lamp"], ids["Kettle"]}
    assert not any(v.startswith("=") for r in table for v in r.values())
    main(["--data", str(world.data_dir), "report", "--json", "--by", "category"])
    said = json.loads(capsys.readouterr().out)
    want = world.contents_report(by="category")
    assert {k: v for k, v in said.items() if k != "made_at"} == json.loads(json.dumps({k: v for k, v in want.items() if k != "made_at"}))
    main(["--data", str(world.data_dir), "report", "--as-of", day(3)])
    assert "Camera" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["--data", str(world.data_dir), "report", "--as-of", "soon"])


@sc("SC-039-08")
def test_an_assistant_can_read_it(home):
    world, _ = home
    tool = next(t for t in AGENT_TOOLS if t["name"] == "get_contents_report")
    assert tool["annotations"]["readOnlyHint"] is True
    assert execute_tool(world, "get_contents_report", {"as_of": day(4)})["currency_totals"]["EUR"] == 900.0
    with pytest.raises(DomainError):
        execute_tool(world, "get_contents_report", {"as_of": 5})


@sc("SC-039-09")
def test_whats_missing(home):
    world, ids = home
    world.create_item({"name": "Wool coat", "category": "clothing", "purchase": {"price": 5000, "currency": "EUR"}})
    world.create_item({"name": "Drill", "purchase": {"price": 90, "currency": "EUR"}})
    assert [(g["name"], g["missing"]) for g in world.contents_report()["gaps"]] == [
        ("Camera", ["receipt"]), ("Drill", ["serial", "receipt"]), ("Lamp", ["serial", "receipt"])]


@sc("SC-039-10")
def test_reading_changes_nothing(client):
    w = client.app.state.world
    head, status = w.repo.head(), git(w, "status", "--porcelain")
    assert client.get("/api/report/contents", params={"as_of": day(3), "by": "category"}).status_code == 200
    r = client.get("/api/report/contents.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert (w.repo.head(), git(w, "status", "--porcelain")) == (head, status)
