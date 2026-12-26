"""Spec 034: where things belong (homes, out of place, put back) and who has them (lending and borrowing)."""
from datetime import date, timedelta

import pytest
import yaml

from lastseen.belongings import parse_due
from lastseen.util import iso, now

from .conftest import git

sc = pytest.mark.scenario
DRAWER, DESK, DESK_TOP, SHELF = "kitchen-counter-drawer-1", "room-1-desk", "room-1-desk-desk-top", "garage-shelf"


def house(world) -> dict:
    """Kitchen › Counter › Drawer 1, Room 1 › Desk › Desk top, Garage › Shelf, and the Office (away)."""
    loc = world.create_location
    kitchen = loc({"name": "Kitchen", "kind": "room", "parent": "home"})["id"]
    counter = loc({"name": "Counter", "kind": "zone", "parent": kitchen})["id"]
    drawer = loc({"name": "Drawer 1", "kind": "spot", "parent": counter})["id"]
    room = loc({"name": "Room 1", "kind": "room", "parent": "home"})["id"]
    desk = loc({"name": "Desk", "kind": "zone", "parent": room})["id"]
    top = loc({"name": "Desk top", "kind": "spot", "parent": desk})["id"]
    garage = loc({"name": "Garage", "kind": "room", "parent": "home"})["id"]
    shelf = loc({"name": "Shelf", "kind": "zone", "parent": garage})["id"]
    office = loc({"name": "Office", "kind": "virtual", "parent": "home", "phrase": "At the office"})["id"]
    assert (drawer, desk, top, shelf) == (DRAWER, DESK, DESK_TOP, SHELF)
    return {"kitchen": kitchen, "counter": counter, "drawer": drawer, "room": room, "desk": desk, "top": top,
            "garage": garage, "shelf": shelf, "office": office}


def world_of(client):
    return client.app.state.world


def head(w) -> str:
    return w.repo.head()


def n_commits(w) -> int:
    return int(git(w, "rev-list", "--count", "HEAD"))


def subject(w, rev="HEAD") -> str:
    return git(w, "log", "-1", "--format=%s", rev).strip()


def body(w, rev="HEAD") -> list[str]:
    return [l for l in git(w, "log", "-1", "--format=%b", rev).splitlines() if l.startswith("- ")]


def thing(w, name: str, at: str | None = None, hours_ago: float = 0, home: str | None = None, **extra) -> str:
    iid = w.create_item({"name": name, **extra})["id"]
    if home:
        w.update_item(iid, {"home": home})
    if at:
        w.record_sighting({"item": iid, "location": at, "seen_at": iso(now() - timedelta(hours=hours_ago))})
    return iid


def added(w, sha) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for path, rec in w.repo.added_records(sha):
        out.setdefault(path.split("/", 1)[0], []).append(rec)
    return out


def lend(client, item, person="Sam", direction="out", **extra):
    return client.post("/api/loans", json={"item": item, "person": person, "direction": direction, **extra})


def refused(res, status, code=None):
    assert res.status_code == status, res.text
    if code:
        assert res.json()["error"] == code, res.text
    return res.json()


def coming(weekday: int, today: date) -> date:
    """The next `weekday` (Mon = 0) strictly after today."""
    return today + timedelta(days=(weekday - today.weekday() - 1) % 7 + 1)


@sc("SC-034-01")
def test_setting_a_home_is_a_catalogue_commit(empty_client):
    w = world_of(empty_client)
    house(w)
    scissors = thing(w, "Scissors")
    r = empty_client.patch(f"/api/items/{scissors}", json={"home": DRAWER})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["home"] == DRAWER and out["home_place"]["phrase"] == "Drawer 1 of the counter, Kitchen"
    assert subject(w) == "item: home Scissors → Kitchen / Counter / Drawer 1"
    assert w.store.commit(head(w))["kind"] == "catalogue"
    doc = yaml.safe_load((w.repo.root / f"items/{scissors}.yaml").read_text())
    assert doc["home"] == DRAWER and "owner" not in doc
    keys = list(doc)
    assert keys.index("home") == keys.index("category_source") + 1

    w.create_location({"name": "Sam", "kind": "person"})
    before = head(w)
    for bad, code in (("home", "too_vague"), ("elsewhere", "validation_error"), ("nope", "unknown_place"),
                      ("sam", "use_loans")):
        refused(empty_client.patch(f"/api/items/{scissors}", json={"home": bad}), 422, code)
    assert head(w) == before
    assert empty_client.patch(f"/api/items/{scissors}", json={"home": DRAWER}).json()["commit"] is None

    cleared = empty_client.patch(f"/api/items/{scissors}", json={"home": None}).json()
    assert cleared["home"] is None and cleared["home_place"] is None and cleared["commit"]
    assert subject(w) == "item: no home for Scissors"
    assert "home" not in yaml.safe_load((w.repo.root / f"items/{scissors}.yaml").read_text())


@sc("SC-034-02")
def test_out_of_place_lists_only_things_away_from_home(empty_client):
    w = world_of(empty_client)
    p = house(w)
    scissors = thing(w, "Scissors", at=DESK, hours_ago=2, home=DRAWER)
    thing(w, "Tape", at=DESK_TOP, hours_ago=3, home=DESK)                 # inside its home
    drill = thing(w, "Drill", at=SHELF, hours_ago=30, home=SHELF)
    assert lend(empty_client, drill, at=iso(now() - timedelta(hours=5))).status_code == 201
    thing(w, "Glue", at=DESK, hours_ago=10 / 60, home=DRAWER)            # put down 10 minutes ago
    torch = thing(w, "Torch", at=DRAWER, hours_ago=6, home=DRAWER)
    w.create_event({"title": "Office", "place": p["office"], "items": [torch], "at": iso(now() - timedelta(hours=3))})
    thing(w, "Hammer", at=DESK, hours_ago=5)                             # no home

    rows = empty_client.get("/api/organise").json()["out_of_place"]
    assert [r["id"] for r in rows] == [scissors]
    row = rows[0]
    assert row["home_place"]["id"] == DRAWER and row["home_place"]["phrase"] == "Drawer 1 of the counter, Kitchen"
    assert row["since"] == row["last_seen"]["at"] and row["location"]["id"] == DESK
    assert empty_client.get(f"/api/items/{scissors}").json()["away_from_home"] is True


@sc("SC-034-03")
def test_put_back_is_one_commit(empty_client):
    w = world_of(empty_client)
    house(w)
    ids = [thing(w, "Scissors", at=DESK, hours_ago=2, home=DRAWER),
           thing(w, "Tape", at=DESK_TOP, hours_ago=3, home=SHELF),
           thing(w, "Glue", at=SHELF, hours_ago=4, home=DRAWER)]
    count = n_commits(w)
    r = empty_client.post("/api/put-back", json={})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["count"] == 3 and sorted(i["id"] for i in out["items"]) == sorted(ids) and out["skipped"] == []
    assert n_commits(w) == count + 1 and out["commit"] == head(w)
    assert subject(w) == "put back: 3 items" and w.store.commit(head(w))["kind"] == "move"
    recs = added(w, head(w))["sightings"]
    assert sorted((s["item"], s["location"]) for s in recs) == sorted(zip(ids, [DRAWER, SHELF, DRAWER]))
    lines = body(w)
    assert len(lines) == 3 and "- Scissors: Room 1 / Desk → Kitchen / Counter / Drawer 1" in lines
    assert empty_client.get("/api/organise").json()["out_of_place"] == []
    assert empty_client.get(f"/api/items/{ids[1]}").json()["location"]["id"] == SHELF

    # one by id, whatever its age; a thing without a home; nothing left
    w.record_sighting({"item": ids[0], "location": DESK_TOP})
    one = empty_client.post("/api/put-back", json={"items": [ids[0]]})
    assert one.status_code == 201, one.text
    assert subject(w) == "put back: Scissors → Kitchen / Counter / Drawer 1" and len(body(w)) == 1
    loose = thing(w, "Hammer", at=DESK, hours_ago=3)
    before = head(w)
    refused(empty_client.post("/api/put-back", json={"items": [loose]}), 422, "no_home")
    refused(empty_client.post("/api/put-back", json={}), 409, "nothing_to_put_back")
    assert head(w) == before


@sc("SC-034-04")
def test_lending_to_a_new_person(empty_client):
    w = world_of(empty_client)
    p = house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=24 * 30, home=SHELF)
    other = thing(w, "Laptop", at=DESK, hours_ago=1)
    w.create_list({"name": "Office kit", "items": [drill, other], "target": p["office"]})
    guard = lambda: [m["item"] for m in w.leaving_check([{"item": other, "to": p["office"]}], p["office"])]  # noqa: E731
    assert drill in guard()                                  # before the loan, the guard misses it

    due = (now() + timedelta(days=6)).date().isoformat()
    count = n_commits(w)
    r = lend(empty_client, drill, due=due, at=iso(now() - timedelta(days=20)))
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["created_person"] is True and out["person"]["id"] == "sam" and out["person"]["phrase"] == "With Sam"
    assert n_commits(w) == count + 1 and out["commit"] == head(w)
    assert subject(w) == "lent: Drill → Sam" and w.store.commit(head(w))["kind"] == "move"
    files = git(w, "show", "--name-only", "--format=", "HEAD").split()
    assert "locations.yaml" in files and f"items/{drill}.yaml" in files
    assert any(f.startswith("loans/") for f in files) and any(f.startswith("sightings/") for f in files)
    recs = added(w, head(w))
    assert [s["location"] for s in recs["sightings"]] == ["sam"]
    loan = recs["loans"][0]
    assert loan["id"].startswith("l_") and out["loan"]["id"] == loan["id"]
    assert (loan["item"], loan["person"], loan["direction"], loan["due"], loan["from"]) == (drill, "sam", "out", due, SHELF)
    sam = next(l for l in w.repo.read_yaml("locations.yaml") if l["id"] == "sam")
    assert (sam["kind"], sam["parent"], sam["name"]) == ("person", "home", "Sam")

    it = empty_client.get(f"/api/items/{drill}").json()
    assert it["status"] == "with_person"
    assert it["likely"] == [{"location": "sam", "phrase": "With Sam", "p": 1.0}] and it["search_order"] == ["sam"]
    assert it["loan"]["id"] == loan["id"] and it["loan"]["person_name"] == "Sam" and it["loan"]["due"] == due
    assert it["loan"]["days"] == 20 and it["away_from_home"] is False
    organise = empty_client.get("/api/organise").json()
    assert drill not in [i["id"] for i in organise["stale"]] and organise["out_of_place"] == []
    assert drill not in guard()
    routine = w.create_routine({"name": "Fix the bike", "place": p["office"], "items": [{"item": drill}, {"item": other}]})
    run = w.run_routine(routine["id"], dry=True)
    assert [m["item"] for m in run["moves"]] == [other] and [s["id"] for s in run["skipped"]] == [drill]
    packed = empty_client.post(f"/api/lists/{w.all_lists()[0]["id"]}/pack", params={"all": 1})
    assert packed.status_code == 201, packed.text                  # Pack everything leaves what Sam has
    assert [s["item"] for s in added(w, head(w))["sightings"]] == [other]
    assert empty_client.get(f"/api/items/{drill}").json()["status"] == "with_person"
    # a "Sam hasn't got it" check hands it back to the locator
    w.record_check({"item": drill, "location": "sam"})
    assert empty_client.get(f"/api/items/{drill}").json()["status"] == "seen"


@sc("SC-034-05")
def test_getting_it_back(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=DESK, hours_ago=48, home=SHELF)
    loan = lend(empty_client, drill, due=(now() + timedelta(days=6)).date().isoformat()).json()["loan"]
    count = n_commits(w)
    r = empty_client.post(f"/api/loans/{loan['id']}/return", json={})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["to"] == SHELF and out["loan"]["closed_at"] and n_commits(w) == count + 1
    assert subject(w) == "returned: Drill ← Sam" and w.store.commit(head(w))["kind"] == "move"
    recs = added(w, head(w))
    assert [s["location"] for s in recs["sightings"]] == [SHELF]
    assert recs["loans"][0]["closes"] == loan["id"] and recs["loans"][0]["id"].startswith("lc_")
    it = empty_client.get(f"/api/items/{drill}").json()
    assert it["location"]["id"] == SHELF and it["loan"] is None and it["status"] == "seen"
    assert empty_client.get("/api/loans", params={"open": 1}).json() == []
    before = head(w)
    refused(empty_client.post(f"/api/loans/{loan['id']}/return", json={}), 409, "already_returned")
    assert head(w) == before

    # no home: back to where it was before the loan; or anywhere you say
    ladder = thing(w, "Ladder", at=DESK_TOP, hours_ago=5)
    l2 = lend(empty_client, ladder, person="sam").json()
    assert l2["created_person"] is False and l2["person"]["id"] == "sam"
    back = empty_client.post(f"/api/loans/{l2['loan']['id']}/return", json={}).json()
    assert back["to"] == DESK_TOP
    l3 = lend(empty_client, ladder, person="SAM").json()      # the same person, whatever the case
    assert l3["person"]["id"] == "sam"
    assert empty_client.post(f"/api/loans/{l3['loan']['id']}/return", json={"to": DRAWER}).json()["to"] == DRAWER
    refused(empty_client.post("/api/loans/l_nope/return", json={}), 404, "not_found")

    # an archived thing can still come back, so its loan doesn't stay open for good
    l4 = lend(empty_client, ladder).json()["loan"]
    w.archive_item(ladder)
    assert [r["id"] for r in empty_client.get("/api/loans", params={"open": 1}).json()] == [l4["id"]]
    gone = empty_client.post(f"/api/loans/{l4['id']}/return", json={})
    assert gone.status_code == 201, gone.text
    assert empty_client.get("/api/loans", params={"open": 1}).json() == []


@sc("SC-034-06")
def test_open_and_overdue_loans(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=24 * 12)
    book = thing(w, "Book", at=DESK, hours_ago=24 * 12)
    tape = thing(w, "Tape", at=DESK, hours_ago=24 * 12)
    today = now().date()
    late = lend(empty_client, drill, due=(today - timedelta(days=3)).isoformat(),
                at=iso(now() - timedelta(days=10))).json()["loan"]
    lend(empty_client, book, person="Priya", at=iso(now() - timedelta(days=4)))
    done = lend(empty_client, tape, at=iso(now() - timedelta(days=2))).json()["loan"]
    empty_client.post(f"/api/loans/{done['id']}/return", json={})

    rows = empty_client.get("/api/loans", params={"open": 1}).json()
    assert [r["item"]["id"] for r in rows] == [drill, book]
    first, second = rows
    assert first["id"] == late["id"] and first["overdue_days"] == 3 and first["days"] == 10
    assert first["person"] == {"id": "sam", "name": "Sam", "phrase": "With Sam"} and first["closed_at"] is None
    assert second["overdue_days"] is None and second["due"] is None and second["days"] == 4
    every = empty_client.get("/api/loans").json()
    assert {r["id"] for r in every} == {late["id"], second["id"], done["id"]}
    assert next(r for r in every if r["id"] == done["id"])["closed_at"]


@sc("SC-034-07")
def test_borrowed_things(empty_client):
    w = world_of(empty_client)
    house(w)
    tent = thing(w, "Tent")
    r = lend(empty_client, tent, person="Priya", direction="in")
    assert r.status_code == 201, r.text
    loan = r.json()["loan"]
    assert subject(w) == "borrowed: Tent ← Priya" and w.store.commit(head(w))["kind"] == "move"
    assert loan["direction"] == "in" and loan["from"] is None
    assert yaml.safe_load((w.repo.root / f"items/{tent}.yaml").read_text())["owner"] == "priya"
    it = empty_client.get(f"/api/items/{tent}").json()
    assert it["owner"] == "priya" and it["owner_place"]["phrase"] == "With Priya" and it["loan"]["direction"] == "in"
    before = head(w)
    refused(lend(empty_client, tent, person="Sam"), 409, "not_yours")
    assert head(w) == before

    # where a borrowed thing is now, in the same commit
    book = thing(w, "Book")
    lend(empty_client, book, person="priya", direction="in", location=DESK)
    assert added(w, head(w))["sightings"][0]["location"] == DESK
    assert empty_client.get(f"/api/items/{book}").json()["location"]["id"] == DESK

    back = empty_client.post(f"/api/loans/{loan['id']}/return", json={})
    assert back.status_code == 201, back.text
    assert subject(w) == "gave back: Tent → Priya"
    it = empty_client.get(f"/api/items/{tent}").json()
    assert it["location"]["id"] == "priya" and it["loan"] is None and it["owner"] == "priya"
    assert [r["item"]["id"] for r in empty_client.get("/api/loans", params={"open": 1}).json()] == [book]


@sc("SC-034-08")
def test_quick_log_lending(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=5)
    passport = thing(w, "Passport", at=DESK, hours_ago=5)
    before = head(w)
    pre = empty_client.post("/api/quick", json={"text": "lent the drill to sam till friday"}).json()
    assert pre["intent"] == "lend" and pre["item_ids"] == [drill] and pre["ready"], pre
    assert pre["person"] == {"id": None, "name": "Sam", "new": True}
    assert pre["due"] == coming(4, now().date()).isoformat()
    assert "new person: Sam" in pre["summary"] or pre["person"]["new"]
    assert head(w) == before

    done = empty_client.post("/api/quick", json={"text": "lent the drill to sam till friday", "apply": True})
    assert done.status_code == 200, done.text
    assert done.json()["commit"] == head(w) and subject(w) == "lent: Drill → Sam"
    assert empty_client.get(f"/api/items/{drill}").json()["loan"]["due"] == pre["due"]

    mum = empty_client.post("/api/quick", json={"text": "gave passport to mum"}).json()
    assert mum["intent"] == "lend" and mum["item_ids"] == [passport] and mum["person"]["name"] == "Mum" and mum["due"] is None
    empty_client.post("/api/quick", json={"text": "gave passport to mum", "apply": True})
    assert subject(w) == "lent: Passport → Mum"
    # Sam is known now: not new any more
    again = empty_client.post("/api/quick", json={"text": "lend the passport to sam"}).json()
    assert again["person"] == {"id": "sam", "name": "Sam", "new": False}
    assert not again["ready"] and any("already" in p for p in again["problems"])


@sc("SC-034-09")
def test_people_with_open_loans_cant_be_deleted(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=5)
    lend(empty_client, drill)
    thing(w, "Scissors", home=DRAWER)
    before = head(w)
    err = refused(empty_client.delete("/api/locations/sam"), 409, "location_in_use")
    assert err["loans"] == 1 and "Sam has 1 of your things" in err["detail"]
    assert head(w) == before
    # the Places page's People: what each has of yours, and what you have of theirs
    lend(empty_client, thing(w, "Tent"), person="Sam", direction="in")
    sam = next(p for p in empty_client.get("/api/locations").json()[0]["children"] if p["id"] == "sam")
    assert (sam["open_loans"], sam["borrowed_from"]) == (1, 1)
    before = head(w)                     # the borrowed tent was two commits: refusals since then write nothing
    err = refused(empty_client.delete(f"/api/locations/{DRAWER}"), 409, "location_in_use")
    assert err["homes"] == 1 and "Scissors lives here" in err["detail"]
    assert head(w) == before
    # a person nobody has anything from can go
    w.create_location({"name": "Alex", "kind": "person"})
    assert empty_client.delete("/api/locations/alex").status_code == 204
    # nor someone a thing belongs to, so its owner never points at nobody
    w.create_location({"name": "Jo", "kind": "person"})
    rope = thing(w, "Rope", at=SHELF, hours_ago=5)
    w.update_item(rope, {"owner": "jo"})
    err = refused(empty_client.delete("/api/locations/jo"), 409, "location_in_use")
    assert err["owns"] == 1 and "Rope is Jo's" in err["detail"]


@sc("SC-034-10")
def test_rebuild_keeps_homes_and_loans(empty_client):
    w = world_of(empty_client)
    house(w)
    thing(w, "Scissors", at=DESK, hours_ago=3, home=DRAWER)
    drill = thing(w, "Drill", at=SHELF, hours_ago=30, home=SHELF)
    ladder = thing(w, "Ladder", at=DESK, hours_ago=30)
    tent = thing(w, "Tent")
    open_loan = lend(empty_client, drill, due=(now() + timedelta(days=3)).date().isoformat()).json()
    closed = lend(empty_client, ladder, person="Priya").json()
    empty_client.post(f"/api/loans/{closed['loan']['id']}/return", json={})
    undone = lend(empty_client, thing(w, "Book", at=DESK, hours_ago=2)).json()
    assert empty_client.post(f"/api/commits/{undone['commit']}/undo").status_code == 201
    lend(empty_client, tent, person="priya", direction="in")
    assert open_loan["commit"]
    # given back and borrowed again: the second borrow doesn't change the file, so its version stays put
    rope = thing(w, "Rope")
    first = lend(empty_client, rope, person="priya", direction="in").json()
    empty_client.post(f"/api/loans/{first['loan']['id']}/return", json={})
    assert lend(empty_client, rope, person="priya", direction="in").status_code == 201

    snap = w.store.snapshot()
    assert len(snap["loans"]) == 8 and any("retracts" not in r for r in w.repo.read_jsonl_dir("loans"))
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-034-12")
def test_undo_for_loans(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=5)
    undo = lambda sha: empty_client.post(f"/api/commits/{sha}/undo")  # noqa: E731
    opened = lambda: [r["id"] for r in empty_client.get("/api/loans", params={"open": 1}).json()]  # noqa: E731

    first = lend(empty_client, drill).json()
    r = undo(first["commit"])
    assert r.status_code == 201, r.text
    assert r.json()["done"] == "Undone: the loan of Drill. Drill → Shelf, Garage"
    it = empty_client.get(f"/api/items/{drill}").json()
    assert it["location"]["id"] == SHELF and it["loan"] is None and it["status"] == "seen" and opened() == []

    second = lend(empty_client, drill).json()
    back = empty_client.post(f"/api/loans/{second['loan']['id']}/return", json={}).json()
    refused(undo(second["commit"]), 409, "undo_return_first")
    r = undo(back["commit"])
    assert r.status_code == 201, r.text
    assert r.json()["done"] == "Undone: Drill is with Sam again"
    assert empty_client.get(f"/api/items/{drill}").json()["status"] == "with_person" and opened() == [second["loan"]["id"]]
    assert undo(second["commit"]).status_code == 201           # the return is undone, so the loan can be
    assert opened() == []

    tent = thing(w, "Tent")
    borrowed = lend(empty_client, tent, person="Priya", direction="in").json()
    r = undo(borrowed["commit"])
    assert r.status_code == 201, r.text
    assert r.json()["done"] == "Undone: borrowed Tent"
    assert "owner" not in yaml.safe_load((w.repo.root / f"items/{tent}.yaml").read_text())
    assert empty_client.get(f"/api/items/{tent}").json()["owner"] is None

    scissors = thing(w, "Scissors", at=DESK, hours_ago=3, home=DRAWER)
    put = empty_client.post("/api/put-back", json={}).json()
    assert undo(put["commit"]).status_code == 201
    assert empty_client.get(f"/api/items/{scissors}").json()["location"]["id"] == DESK


@sc("SC-034-13")
def test_loans_refuse_what_makes_no_sense(empty_client):
    w = world_of(empty_client)
    p = house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=5)
    lend(empty_client, drill)
    gone = thing(w, "Old saw", at=SHELF, hours_ago=5)
    w.archive_item(gone)
    saw = thing(w, "Saw", at=SHELF, hours_ago=5)
    before = head(w)
    refused(lend(empty_client, drill, person="Priya"), 409, "already_on_loan")
    for name in ("sam@example.com", "+44 7700 900123", "https://example.com/sam", "   ", "x" * 41):
        refused(lend(empty_client, saw, person=name), 422)
    refused(lend(empty_client, saw, at=iso(now() - timedelta(days=2)),
                 due=(now() - timedelta(days=5)).date().isoformat()), 422, "validation_error")
    refused(lend(empty_client, saw, due="next tuesday-ish"), 422, "validation_error")
    refused(lend(empty_client, saw, person=p["kitchen"]), 422, "not_a_person")
    refused(lend(empty_client, gone), 404, "not_found")
    refused(lend(empty_client, saw, direction="sideways"), 422)
    refused(lend(empty_client, saw, direction="out", location=DESK), 422, "validation_error")
    refused(empty_client.post("/api/sightings", json={"item": saw, "location": "sam"}), 422, "use_loans")
    refused(empty_client.post("/api/events", json={"title": "Visit", "place": "sam", "items": [saw]}), 422, "use_loans")
    refused(empty_client.post("/api/lists", json={"name": "For Sam", "items": [saw], "target": "sam"}), 422, "use_loans")
    refused(empty_client.post("/api/sightings/bulk", json={"items": [saw], "location": "sam"}), 422, "use_loans")
    for patch in ({"name": "sam@example.com"}, {"name": "Sam 07700 900123"}, {"phrase": "www.sam.example.com"}):
        refused(empty_client.patch("/api/locations/sam", json=patch), 422, "validation_error")
    refused(empty_client.post("/api/locations", json={"name": "Jo", "kind": "person", "phrase": "jo@example.com"}),
            422, "validation_error")
    assert head(w) == before


@sc("SC-034-14")
def test_the_diary_says_what_happened(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=5)
    tent = thing(w, "Tent")
    due = date.today() + timedelta(days=6)
    loan = lend(empty_client, drill, due=due.isoformat()).json()
    empty_client.post(f"/api/loans/{loan['loan']['id']}/return", json={})
    t = lend(empty_client, tent, person="Priya", direction="in").json()
    empty_client.post(f"/api/loans/{t['loan']['id']}/return", json={})
    scissors = thing(w, "Scissors", at=DESK, hours_ago=3, home=DRAWER)
    thing(w, "Tape", at=DESK, hours_ago=3, home=DRAWER)
    thing(w, "Glue", at=DESK, hours_ago=3, home=DRAWER)
    empty_client.post("/api/put-back", json={})
    third = lend(empty_client, drill).json()
    empty_client.post(f"/api/commits/{third['commit']}/undo")

    sentences = [c["sentence"] for c in empty_client.get("/api/commits", params={"limit": 50}).json()["commits"]]
    for want in ("You lent Drill to Sam", "You got Drill back from Sam", "You borrowed Tent from Priya",
                 "You gave Tent back to Priya", "You put Glue, Scissors and Tape back where they live",
                 "You said Scissors lives at Drawer 1 of the counter, Kitchen", "You undid: lent Drill"):
        assert want in sentences, (want, sentences)
    detail = empty_client.get(f"/api/commits/{loan['commit']}").json()
    lines = [l for c in detail["changes"] if c["object"] == "log" and c["log"] == "loans" for l in c["lines"]]
    year = f" {due.year}" if due.year != date.today().year else ""          # the last week of December
    assert lines == [f"Drill: lent to Sam, due {due:%a} {due.day} {due:%b}{year}"]
    fields = [c for c in empty_client.get(f"/api/commits/{w.store.commits(item=scissors, kinds=['catalogue'], limit=1)[0]['sha']}").json()["changes"]
              if c["object"] == "item"][0]["field_changes"]
    assert {"field": "Lives at", "before": None, "after": "Kitchen / Counter / Drawer 1"} in fields


@sc("SC-034-15")
def test_quick_log_returns_borrowing_and_homes(empty_client):
    w = world_of(empty_client)
    house(w)
    drill = thing(w, "Drill", at=SHELF, hours_ago=5)
    tent = thing(w, "Tent")
    scissors = thing(w, "Scissors", at=DESK, hours_ago=5)
    loan = lend(empty_client, drill).json()["loan"]
    before = head(w)
    quick = lambda text, **kw: empty_client.post("/api/quick", json={"text": text, **kw})  # noqa: E731
    for text in ("sam gave back the drill", "got the drill back", "got the drill back from sam", "Sam gave me the drill back"):
        pre = quick(text).json()
        assert pre["intent"] == "loan_return" and pre["item_ids"] == [drill] and pre["ready"], (text, pre)
        assert pre["loan"]["id"] == loan["id"]
    wrong = quick("got the drill back from alex").json()
    assert wrong["intent"] == "loan_return" and not wrong["ready"] and "Sam" in " ".join(wrong["problems"])
    not_lent = quick("got the tent back").json()
    assert not not_lent["ready"]
    for text in ("borrowed priya's tent", "borrowed the tent from priya"):
        pre = quick(text).json()
        assert pre["intent"] == "borrow" and pre["item_ids"] == [tent] and pre["person"]["name"] == "Priya", (text, pre)
    home = quick("scissors live in the kitchen drawer").json()
    assert home["intent"] == "home" and home["item_ids"] == [scissors] and home["place"]["id"] == DRAWER and home["ready"]
    assert quick("the scissors belong in the kitchen drawer").json()["intent"] == "home"
    assert head(w) == before

    assert quick("sam gave back the drill", apply=True).status_code == 200
    assert subject(w) == "returned: Drill ← Sam"
    quick("borrowed priya's tent", apply=True)
    assert subject(w) == "borrowed: Tent ← Priya"
    back = quick("gave the tent back to priya").json()
    assert back["intent"] == "loan_return" and back["item_ids"] == [tent] and back["ready"]
    quick("gave the tent back to priya", apply=True)
    assert subject(w) == "gave back: Tent → Priya"
    quick("scissors live in the kitchen drawer", apply=True)
    assert subject(w) == "item: home Scissors → Kitchen / Counter / Drawer 1"
    # the way back from a trip isn't a loan
    for text in ("got back from the gym", "the kids returned from school", "got back home"):
        assert quick(text).json()["intent"] != "loan_return", text
    assert quick("we go in the car").json()["intent"] != "home"
    # an ordinary sighting never lands on a person
    assert quick("drill in priya").json()["place"] is None


@sc("SC-034-16")
def test_due_dates_in_words():
    sat = date(2026, 10, 3)                      # a Saturday
    assert parse_due("friday", sat) == date(2026, 10, 9)
    assert parse_due("Fri", sat) == date(2026, 10, 9)
    assert parse_due("friday", date(2026, 10, 9)) == date(2026, 10, 16)      # on a Friday: next week's
    assert parse_due("saturday", sat) == date(2026, 10, 10)
    assert parse_due("tomorrow", sat) == date(2026, 10, 4)
    assert parse_due("next week", sat) == date(2026, 10, 10)
    assert parse_due("2026-10-09", sat) == date(2026, 10, 9)
    assert parse_due("9 oct", sat) == date(2026, 10, 9) == parse_due("oct 9", sat) == parse_due("9th October", sat)
    assert parse_due("9 jan", sat) == date(2027, 1, 9)                       # already past this year: next year's
    for bad in ("", "soon", "31 feb", "the drill", "2026-13-01"):
        assert parse_due(bad, sat) is None
