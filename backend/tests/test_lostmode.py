"""Spec 033: lost mode, a guided search that re-ranks after every "not here" and learns what each place costs to
search."""
import re
from datetime import timedelta

import pytest

from lastseen.util import iso, new_id, now

from .conftest import git

sc = pytest.mark.scenario
SESSION = re.compile(r"qs_\d{8}T\d{6}_[0-9a-f]{6}")
DRAWER, WARDROBE, SOFA = "room-1-desk-drawer-1", "room-1-wardrobe-top-shelf", "living-room-sofa-side-table"


def world_of(client):
    return client.app.state.world


def head(w) -> str:
    return w.repo.head()


def n_commits(w) -> int:
    return int(git(w, "rev-list", "--count", "HEAD"))


def passport_around(client) -> None:
    """Passport: on the wardrobe's top shelf 21 days ago (the sample), in the bag yesterday, now in Drawer 1."""
    t = now()
    for loc, hours in (("bag", 30), (DRAWER, 2)):
        r = client.post("/api/sightings", json={"item": "passport", "location": loc, "seen_at": iso(t - timedelta(hours=hours))})
        assert r.status_code == 201


def start(client, item="passport") -> dict:
    r = client.get(f"/api/lost/{item}")
    assert r.status_code == 200
    return r.json()


def stop(client, session, location, result="not_here", item="passport"):
    return client.post(f"/api/lost/{item}/stop", json={"session": session, "location": location, "result": result})


def added(w, sha) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for path, rec in w.repo.added_records(sha):
        out.setdefault(path.split("/", 1)[0], []).append(rec)
    return out


@sc("SC-033-01")
def test_starting_lost_mode_writes_nothing(client):
    passport_around(client)
    w = world_of(client)
    before = head(w)
    view = start(client)
    assert head(w) == before
    assert SESSION.fullmatch(view["session"]) and view["started_at"]
    assert view["item"]["id"] == "passport" and view["item"]["name"] == "Passport" and view["status"] == "seen"
    order = view["order"]
    assert order and all(r["location"] != "elsewhere" for r in order)
    assert order[0]["location"] == DRAWER
    for r in order:
        assert r["phrase"] and 0 <= r["p"] <= 1 and 1 <= r["cost_s"] <= 3600 and r["checked_at"] is None
    likely = [r for r in order if r["why"] == "likely"]
    assert likely and all(r["p"] > 0 for r in likely) and order[:len(likely)] == likely
    ratios = [r["p"] / r["cost_s"] for r in likely]
    assert all(a >= b - 1e-6 for a, b in zip(ratios, ratios[1:]))
    # then the other places it has been, newest first, though the locator gives them under 1%
    assert [r["location"] for r in order[len(likely):]] == ["bag", WARDROBE]
    assert all(r["why"] == "before" and r["seen_at"] for r in order[len(likely):])
    assert view["stops"] == [] and view["ended"] is None
    assert 0 <= view["elsewhere_p"] < 1

    again = client.get("/api/lost/passport", params={"session": view["session"]}).json()
    assert again["session"] == view["session"] and again["started_at"] == view["started_at"]
    assert head(w) == before


@sc("SC-033-02")
def test_not_here_re_ranks_via_a_check_commit(client):
    passport_around(client)
    w = world_of(client)
    view = start(client)
    s, first = view["session"], view["order"][0]["location"]
    n = n_commits(w)
    r = stop(client, s, first)
    assert r.status_code == 201, r.text
    body = r.json()
    assert n_commits(w) == n + 1
    assert git(w, "log", "-1", "--format=%s").startswith("checked: Passport not at ")
    checks = added(w, body["commit"])["checks"]
    assert len(checks) == 1 and checks[0]["session"] == s and checks[0]["location"] == first
    assert next(c for c in w.store.checks_for("passport") if c["id"] == checks[0]["id"])["session"] == s
    assert body["order"][0]["location"] != first
    assert body["order"][-1]["location"] == first and body["order"][-1]["checked_at"]
    assert [(x["location"], x["result"]) for x in body["stops"]] == [(first, "not_here")]
    assert body["stops"][0]["phrase"]


@sc("SC-033-03")
def test_found_writes_the_sighting_and_the_session_in_one_commit(client):
    passport_around(client)
    w = world_of(client)
    s = start(client)["session"]
    for loc in (DRAWER, WARDROBE):
        assert stop(client, s, loc).status_code == 201
    n = n_commits(w)
    r = stop(client, s, "bag", "found")
    assert r.status_code == 201, r.text
    body = r.json()
    sha = body["commit"]
    assert n_commits(w) == n + 1
    assert git(w, "log", "-1", "--format=%s").strip() == "found: Passport @ Bag"
    message = git(w, "log", "-1", "--format=%B")
    assert "- after 3 stops, " in message and "Kind: move" in message and "Items: passport" in message
    files = git(w, "show", "--name-only", "--format=", sha).split()
    assert "items/passport.yaml" in files
    assert any(f.startswith("sightings/") for f in files) and any(f.startswith("searches/") for f in files)
    logs = added(w, sha)
    (sighting,) = logs["sightings"]
    assert sighting["location"] == "bag" and sighting["source"] == "manual" and sighting["note"] == "found after 3 stops"
    (search,) = logs["searches"]
    assert search["id"].startswith("q_") and search["session"] == s and search["item"] == "passport"
    assert search["result"] == "found" and search["found_at"] == "bag"
    assert [(x["location"], x["result"]) for x in search["stops"]] == [
        (DRAWER, "not_here"), (WARDROBE, "not_here"), ("bag", "found")]
    assert search["started_at"] <= search["stops"][0]["at"] <= search["ended_at"]
    assert w.store.commit(sha)["kind"] == "move"
    assert client.get("/api/items/passport").json()["location"]["id"] == "bag"
    assert body["ended"]["result"] == "found" and body["ended"]["found_at"] == "bag" and body["ended"]["stops"] == 3
    assert client.get("/api/lost/passport", params={"session": s}).json()["ended"]["result"] == "found"


@sc("SC-033-04")
def test_giving_up(client):
    passport_around(client)
    w = world_of(client)
    s = start(client)["session"]
    last = client.get("/api/items/passport").json()["last_seen"]
    for loc in (DRAWER, WARDROBE, "bag", SOFA):
        assert stop(client, s, loc).status_code == 201
    n = n_commits(w)
    r = client.post("/api/lost/passport/end", json={"session": s})
    assert r.status_code == 201, r.text
    assert n_commits(w) == n + 1
    assert git(w, "log", "-1", "--format=%s").strip() == "searched: Passport (gave up after 4 stops)"
    assert w.store.commit(r.json()["commit"])["kind"] == "check"
    (search,) = added(w, r.json()["commit"])["searches"]
    assert search["result"] == "gave_up" and search["found_at"] is None and len(search["stops"]) == 4
    assert client.get("/api/items/passport").json()["last_seen"] == last
    assert r.json()["ended"]["result"] == "gave_up"

    empty = start(client)["session"]
    before = head(w)
    r = client.post("/api/lost/passport/end", json={"session": empty})
    assert r.status_code == 200 and r.json()["commit"] is None and head(w) == before


@sc("SC-033-05")
def test_learnt_search_cost_suggestions(sample):
    w = sample
    t0 = now() - timedelta(days=3)

    def search(at, gap):
        s = new_id("qs", at)
        w.lost_stop("wallet", {"session": s, "location": DRAWER, "result": "not_here"}, at + timedelta(seconds=gap))
        w.lost_stop("wallet", {"session": s, "location": "bag", "result": "found"}, at + timedelta(seconds=gap + 70))

    def suggestion(lid):
        return next((x for x in w.organise()["search_cost_suggestions"] if x["location"] == lid), None)

    search(t0, 88)
    search(t0 + timedelta(hours=1), 92)
    assert suggestion(DRAWER) is None                                   # 2 searches aren't enough
    search(t0 + timedelta(hours=2), 90)
    got = suggestion(DRAWER)
    assert got == {"location": DRAWER, "phrase": w.phrase(DRAWER), "current_s": 20, "own_s": None,
                   "observed_s": 90, "samples": 3}
    assert suggestion("bag") is None                                    # a find isn't a full search
    w.update_location(DRAWER, {"search_cost_s": 90})
    assert suggestion(DRAWER) is None


@sc("SC-033-06")
def test_elsewhere_hints_from_trips(client):
    w = world_of(client)
    view = start(client, "macbook-charger")
    s = view["session"]
    assert view["elsewhere_p"] < 0.3 and view["elsewhere_hints"] == []      # places left, Somewhere else unlikely
    for r in view["order"]:
        assert stop(client, s, r["location"], item="macbook-charger").status_code == 201
    view = client.get("/api/lost/macbook-charger", params={"session": s}).json()
    assert all(r["checked_at"] for r in view["order"])                      # nothing is left to try
    assert view["elsewhere_p"] > 0.1
    office = next(h for h in view["elsewhere_hints"] if h["location"] == "office")
    assert "Office by car" in office["reason"] and office["event"]["title"] == "Office by car"
    assert office["phrase"] == w.phrase("office") and office["checked_at"]
    assert all(h["location"] not in ("home", "elsewhere") for h in view["elsewhere_hints"])


@sc("SC-033-07")
def test_quick_lost_my_passport_navigates(client):
    w = world_of(client)
    before = head(w)
    r = client.post("/api/quick", json={"text": "can't find my passport", "apply": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["intent"] == "search" and body["navigate"] == "#/lost/passport" and body["ready"]
    assert body["summary"] == "Help me find Passport" and body["item_ids"] == ["passport"] and not body["applied"]
    assert head(w) == before
    for text, iid in (("Can’t find the umbrella", "umbrella"), ("looking for my wallet", "wallet"),
                      ("where did I put the passport?", "passport"), ("help me find my wallet", "wallet")):
        got = client.post("/api/quick", json={"text": text}).json()
        assert (got["intent"], got["navigate"]) == ("search", f"#/lost/{iid}"), text
    keys = client.post("/api/quick", json={"text": "lost my keys"}).json()
    row = keys["items"][0]
    assert keys["intent"] == "search" and {"house-keys", "car-key-fob"} <= {row["match"]["id"], *(a["id"] for a in row["alternatives"])}
    bare = client.post("/api/quick", json={"text": "can't find"}).json()
    assert bare["intent"] == "search" and not bare["ready"] and bare["problems"]
    assert client.post("/api/quick", json={"text": "can't find", "apply": True}).status_code == 422
    assert head(w) == before


@sc("SC-033-08")
def test_rebuild_keeps_sessions(sample):
    w = sample
    a = w.lost_view("passport")["session"]
    w.lost_stop("passport", {"session": a, "location": "bag", "result": "not_here"})
    w.lost_stop("passport", {"session": a, "location": DRAWER, "result": "found"})
    b = w.lost_view("umbrella")["session"]
    w.lost_stop("umbrella", {"session": b, "location": "hall-coat-hooks", "result": "not_here"})
    w.lost_end("umbrella", {"session": b})
    c = w.lost_view("wallet")["session"]
    done = w.lost_stop("wallet", {"session": c, "location": "bag", "result": "found"})
    w.undo_commit(done["commit"])
    before = w.store.snapshot()
    assert len(before["searches"]) == 3
    w.rebuild()
    assert w.store.snapshot() == before
    assert w.lost_view("wallet", c)["ended"] is None
    assert w.lost_view("umbrella", b)["ended"]["result"] == "gave_up"


@sc("SC-033-10")
def test_undo_a_find(client):
    passport_around(client)
    w = world_of(client)
    s = start(client)["session"]
    assert stop(client, s, DRAWER).status_code == 201
    found = stop(client, s, "bag", "found").json()
    r = client.post(f"/api/commits/{found['commit']}/undo")
    assert r.status_code == 201, r.text
    assert r.json()["done"].startswith("Undone: Passport → ")
    logs = added(w, r.json()["commit"])
    assert {x["retracts"] for x in logs["sightings"]} == {x["id"] for x in added(w, found["commit"])["sightings"]}
    assert {x["retracts"] for x in logs["searches"]} == {x["id"] for x in added(w, found["commit"])["searches"]}
    assert client.get("/api/items/passport").json()["location"]["id"] == DRAWER
    view = client.get("/api/lost/passport", params={"session": s}).json()
    assert view["ended"] is None and [x["location"] for x in view["stops"]] == [DRAWER]
    assert client.get("/api/commits", params={"limit": 1}).json()["commits"][0]["sentence"] == "You undid: found Passport"
    assert stop(client, s, WARDROBE, "found").status_code == 201        # the search can be finished again

    # Giving up can be undone too: the search record is retracted, its stops stay, and it can go on.
    g = start(client)["session"]
    assert stop(client, g, SOFA).status_code == 201
    ended = client.post("/api/lost/passport/end", json={"session": g}).json()
    r = client.post(f"/api/commits/{ended['commit']}/undo")
    assert r.status_code == 201, r.text
    assert r.json()["done"] == "Undone: the search for Passport. It's open again."
    assert {x["retracts"] for x in added(w, r.json()["commit"])["searches"]} == {
        x["id"] for x in added(w, ended["commit"])["searches"]}
    view = client.get("/api/lost/passport", params={"session": g}).json()
    assert view["ended"] is None and [x["location"] for x in view["stops"]] == [SOFA]
    assert client.get("/api/commits", params={"limit": 1}).json()["commits"][0]["sentence"] == \
        "You undid: the search for Passport"
    assert stop(client, g, "hall-coat-hooks").status_code == 201


@sc("SC-033-11")
def test_lost_mode_refuses_what_makes_no_sense(client):
    passport_around(client)
    w = world_of(client)
    s = start(client)["session"]
    assert stop(client, s, DRAWER).status_code == 201
    before = head(w)

    def refused(r, status, code):
        assert r.status_code == status, r.text
        assert r.json()["error"] == code
        assert head(w) == before

    refused(stop(client, s, DRAWER), 409, "already_checked")
    refused(stop(client, s, "home"), 422, "too_vague")
    refused(stop(client, s, "elsewhere"), 422, "too_vague")
    refused(stop(client, s, "elsewhere", "found"), 422, "too_vague")
    refused(stop(client, s, "nowhere-at-all"), 404, "not_found")
    refused(stop(client, "abc", "bag"), 422, "validation_error")
    refused(stop(client, new_id("qs", now() + timedelta(days=1)), "bag"), 422, "validation_error")
    refused(client.get("/api/lost/passport", params={"session": "x_1"}), 422, "validation_error")
    refused(client.post("/api/lost/passport/stop", json={"session": s, "location": "bag", "result": "maybe"}),
            422, "validation_error")

    assert stop(client, s, "bag", "found").status_code == 201
    before = head(w)
    refused(stop(client, s, WARDROBE), 409, "search_ended")
    refused(stop(client, s, WARDROBE, "found"), 409, "search_ended")
    refused(client.post("/api/lost/passport/end", json={"session": s}), 409, "search_ended")

    client.delete("/api/items/screwdriver-set")
    before = head(w)
    refused(client.get("/api/lost/screwdriver-set"), 404, "not_found")
    refused(stop(client, s, "bag", item="screwdriver-set"), 404, "not_found")


@sc("SC-033-12")
def test_the_diary_says_what_happened(client):
    passport_around(client)
    w = world_of(client)
    s = start(client)["session"]
    for loc in (DRAWER, WARDROBE):
        stop(client, s, loc)
    found = stop(client, s, "bag", "found").json()
    page = client.get("/api/commits", params={"limit": 1}).json()["commits"]
    assert page[0]["sentence"] == "You found Passport in your bag after 3 stops"
    detail = client.get(f"/api/commits/{found['commit']}").json()
    log = next(c for c in detail["changes"] if c["object"] == "log" and c["log"] == "searches")
    assert log["lines"] == ["Passport: found in your bag after 3 stops"]

    s = start(client)["session"]
    for loc in (DRAWER, WARDROBE, SOFA, "hall-coat-hooks"):
        stop(client, s, loc)
    client.post("/api/lost/passport/end", json={"session": s})
    assert client.get("/api/commits", params={"limit": 1}).json()["commits"][0]["sentence"] == \
        "You looked for Passport in 4 places and stopped for now"
    assert w.store.commit(git(w, "rev-parse", "HEAD").strip())["items"] == ["passport"]


@sc("SC-033-13")
def test_places_like_it_when_the_list_runs_out(client):
    w = world_of(client)
    view = start(client, "usb-c-charger")
    s = view["session"]
    order = [r["location"] for r in view["order"]]
    for loc in order:
        assert stop(client, s, loc, item="usb-c-charger").status_code == 201
    view = client.get("/api/lost/usb-c-charger", params={"session": s}).json()
    assert all(r["checked_at"] for r in view["order"])
    cat = w.store.item("usb-c-charger")["category"]
    same = {i["last_seen"]["location"] for i in w.store.items() if i["category"] == cat and i["id"] != "usb-c-charger"
            and i.get("last_seen")} - set(order) - {"home", "elsewhere"}
    like = [x for x in view["similar"] if x["reason"].endswith((" is here", " are here"))]
    assert same and like and {x["location"] for x in like} <= same
    assert view["similar"][:len(like)] == like                              # things of its kind first
    assert not {x["location"] for x in view["similar"]} & set(order)
    for x in view["similar"]:
        assert x["phrase"] and x["reason"] and x["cost_s"] >= 1

    # The umbrella is the only thing of its kind ("Other"): the places near where it was last seen instead.
    s = start(client, "umbrella")["session"]
    view = stop(client, s, "hall-coat-hooks", item="umbrella").json()
    near = {x["location"] for x in view["similar"]}
    assert near and near <= {l for l in w.locations if "hall" in w.ancestors(l)} - {"hall", "hall-coat-hooks"}
    assert "hall-entry-table" not in near                                   # its Key bowl is offered instead
    assert all(x["reason"] == "near Coat hooks, where it was last seen" for x in view["similar"])
