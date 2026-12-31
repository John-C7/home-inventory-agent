"""Spec 060: a change sent twice is saved once, a phone can ask what changed, and an edit can't quietly undo someone else's."""
import io
import json
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lastseen import phone_api
from lastseen.api import create_app
from lastseen.service import World
from lastseen.util import iso, now

from .conftest import app_client

sc = pytest.mark.scenario
OP = "X-Lastseen-Op"
A, B, C = "a" * 20, "b" * 20, "c" * 20


@pytest.fixture
def world(client) -> World:
    return client.app.state.world


def see(client, op=A, item="wallet", location="bag", **more):
    return client.post("/api/sightings", json={"item": item, "location": location} | more, headers={OP: op} if op else {})


def commits(world) -> int:
    return int(world.repo.git("rev-list", "--count", "HEAD"))


# ── once ────────────────────────────────────────────────────────────────────
@sc("SC-060-01")
def test_a_change_sent_twice_is_saved_once(client, world):
    before = commits(world)
    first = see(client)
    again = see(client)
    assert first.status_code == 201 and commits(world) == before + 1
    assert again.status_code == 200 and again.json() == {
        "already_saved": True, "commit": first.json()["commit"], "items": ["wallet"], "event": None, "message": "seen: Wallet @ Bag"}
    assert see(client, B).status_code == 201 and commits(world) == before + 2        # you did see it twice
    assert see(client, None).json()["commit"] and commits(world) == before + 3


@sc("SC-060-01")
def test_every_change_a_phone_makes_can_be_sent_again(client, world):
    thing = {"name": "Umbrella", "location": "bag"}
    rid, lid = client.get("/api/routines").json()[0]["id"], client.get("/api/lists").json()[0]["id"]
    calls = [("post", "/api/items", thing), ("patch", "/api/items/wallet", {"notes": "black"}),
             ("post", "/api/quick", {"text": "keys and wallet not in the bag", "apply": True}),
             ("post", "/api/sightings/bulk", {"items": ["wallet", "house-keys"], "location": "office"}),
             ("post", "/api/checks", {"item": "wallet", "location": "bag"}),
             ("post", f"/api/lists/{lid}/pack?all=1", {}), ("post", f"/api/routines/{rid}/run", {})]
    for n, (method, path, body) in enumerate(calls):
        op, before = {OP: f"operation-number-{n:04}"}, commits(world)
        first = client.request(method, path, json=body, headers=op)
        assert first.status_code in (200, 201), (path, first.text)
        assert commits(world) == before + 1, path                                    # one id stands for one commit
        again = client.request(method, path, json=body, headers=op).json()
        assert (again.get("already_saved"), again["commit"]) == (True, first.json()["commit"]), path
        assert commits(world) == before + 1, path
    sha = see(client).json()["commit"]
    undo = [client.post(f"/api/commits/{sha}/undo", headers={OP: B}).json() for _ in range(2)]
    assert undo[1]["already_saved"] and undo[0]["commit"] == undo[1]["commit"]
    assert set(phone_api.CALLS) >= {(p.split("?")[0].replace(lid, "{lid}").replace(rid, "{rid}").replace("/wallet", "/{iid}"), m)
                                    for m, p, _ in calls}


@sc("SC-060-02")
def test_two_copies_at_the_same_moment(client, world):
    before, answers = commits(world), []
    other = World(world.data_dir)                       # another program on the same folder, like the assistant's server
    copy = app_client(create_app(world.data_dir))
    threads = [threading.Thread(target=lambda c=c: answers.append(see(c).json())) for c in (client, copy, client, copy)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert commits(world) == before + 1 and len({a["commit"] for a in answers}) == 1
    assert sum(bool(a.get("already_saved")) for a in answers) == 3
    other.store.close(); copy.app.state.world.store.close()


@sc("SC-060-02")
def test_the_id_outlives_sqlite_a_crash_and_a_squash(client, world, monkeypatch, tmp_path):
    first = see(client).json()["commit"]
    kept = world.store.snapshot()
    assert kept["ops"][0][0] == A
    world.rebuild()
    assert world.store.snapshot() == kept and see(client).json()["commit"] == first

    with monkeypatch.context() as m:                    # the program dies after git has it, before SQLite does
        m.setattr(world.repo, "on_commit", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt), world.repo.as_op(_op("d" * 20)):
            world.record_sighting({"item": "wallet", "location": "office"})
    assert world.store.op("d" * 20) is None
    with pytest.raises(Exception) as said, world.repo.as_op(_op("d" * 20)):
        world.record_sighting({"item": "wallet", "location": "office"})
    assert type(said.value).__name__ == "AlreadySaved"
    now_ = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == now_

    world.archive_history(tmp_path / "old.bundle", squash=True)
    again = see(client).json()
    assert again == {"already_saved": True, "commit": world.repo.head(), "items": ["wallet"], "event": None, "message": None}


def _op(op_id):
    from lastseen.worldrepo import Op
    return Op(op_id, "")


@sc("SC-060-03")
def test_an_undo_stays_undone(client, world):
    sha = see(client, location="office").json()["commit"]
    before = world.store.item("wallet")["last_seen"]["location"]
    client.post(f"/api/commits/{sha}/undo")
    assert before == "office" and see(client, location="office").json()["already_saved"]
    assert world.store.item("wallet")["last_seen"]["location"] != "office"
    kept = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == kept and kept["ops"][0][0] == A


@sc("SC-060-03")
def test_an_id_is_only_used_up_by_a_save(client, world):
    assert see(client, item="nothing-like-it").status_code == 404
    assert client.patch("/api/items/wallet", json={"name": "Wallet"}, headers={OP: A}).json()["commit"] is None
    assert see(client).status_code == 201                                            # neither of those used the id
    reused = see(client, item="house-keys")
    assert (reused.status_code, reused.json()["error"], reused.json()["commit"]) == (422, "op_reused", world.repo.head())
    assert see(client, "short").status_code == see(client, "with spaces in it!!").status_code == 422
    assert client.post("/api/context/journal/apply", json={"text": "x"}, headers={OP: B}).json()["error"] == "op_not_here"
    assert client.post("/api/agent/call", json={"tool": "find"}, headers={OP: B}).json()["error"] == "op_not_here"


@sc("SC-060-03")
def test_the_ids_are_not_part_of_the_story(client, world):
    sha = see(client).json()["commit"]
    assert not any(f.startswith("ops/") for f in client.get(f"/api/commits/{sha}").json()["files"])
    assert "ops/" not in json.dumps(client.get("/api/history").json())
    assert "ops/" in world.repo.git("show", "--name-only", "--format=", sha)


# ── what changed ────────────────────────────────────────────────────────────
def copy_of(client) -> dict:
    return client.get("/api/changes").json()


def bring_up_to_date(client, mine: dict) -> dict:
    """What a phone does with the answer."""
    new = client.get("/api/changes", params={"since": mine["head"]}).json()
    if new["full"]:
        return new
    items = {i["id"]: i for i in mine["items"]} | {i["id"]: i for i in new["items"]}
    for gone in new["gone"]:
        items.pop(gone, None)
    return mine | {"head": new["head"], "items": sorted(items.values(), key=lambda i: i["id"]),
                   **{k: new[k] if new[k] is not None else mine[k] for k in ("places", "categories", "lists", "routines")}}


@sc("SC-060-04")
def test_a_copy_kept_up_to_date_equals_a_fresh_one(client, world):
    mine = copy_of(client)
    assert mine["full"] and mine["since"] is None and mine["head"] == world.repo.head() and len(mine["items"]) > 20
    nothing = client.get("/api/changes", params={"since": mine["head"]}).json()
    assert nothing == {"since": mine["head"], "head": mine["head"], "shape": 3, "full": False, "items": [], "gone": [], "places": None,
                       "categories": None, "lists": None, "routines": None}
    moved = see(client, location="office").json()["commit"]
    new = client.get("/api/changes", params={"since": mine["head"]}).json()
    assert [i["id"] for i in new["items"]] == ["wallet"] and new["places"] is None

    client.post(f"/api/commits/{moved}/undo")
    client.post("/api/items", json={"name": "Umbrella", "location": "bag"})
    client.delete("/api/items/passport")
    room = client.post("/api/locations", json={"name": "Attic", "kind": "room", "parent": "home"}).json()
    client.patch(f"/api/locations/{room['id']}", json={"name": "Loft"})
    client.post("/api/lists", json={"name": "Weekend", "items": ["wallet"]})
    client.delete(f"/api/routines/{client.get('/api/routines').json()[0]['id']}")
    client.post("/api/categories", json={"name": "Umbrellas"})
    mine, fresh = bring_up_to_date(client, mine), copy_of(client)
    assert mine["items"] == sorted(fresh["items"], key=lambda i: i["id"])
    assert {k: mine[k] for k in ("head", "places", "categories", "lists", "routines")} == {
        k: fresh[k] for k in ("head", "places", "categories", "lists", "routines")}
    assert next(i for i in mine["items"] if i["id"] == "passport")["archived"]


@sc("SC-060-05")
def test_a_commit_that_is_not_known_means_start_over(client, world, tmp_path):
    old = copy_of(client)["head"]
    for since in ("f" * 40, "f" * 64, "not a commit", "--all", ""):
        assert client.get("/api/changes", params={"since": since}).json()["full"], since
    world.archive_history(tmp_path / "old.bundle", squash=True)
    new = client.get("/api/changes", params={"since": old}).json()
    assert new["full"] and new["head"] == world.repo.head() and new["items"]


@sc("SC-060-05")
def test_what_things_cost_stays_on_the_computer(client):
    text = json.dumps(copy_of(client))
    assert "purchase" not in text and "SAMPLE-0002" not in text


@sc("SC-060-04")
def test_what_another_program_changed_is_in_it(client, world):
    """The assistant's server or the command line may have added the place a moment ago."""
    head = copy_of(client)["head"]
    other = World(world.data_dir)
    attic = other.create_location({"name": "Attic", "kind": "room", "parent": "home"})["id"]
    room = next(p for p in other.store.get_list("locations") if p["kind"] == "room" and p["id"] != attic)
    other.update_location(room["id"], {"name": "Lobby"})
    new = client.get("/api/changes", params={"since": head}).json()
    places = {p["id"]: p for p in new["places"]}
    assert new["head"] == other.repo.head() and places[attic]["path"] == ["Home", "Attic"]
    assert all(p["path"][1] == "Lobby" for p in places.values() if p["parent"] == room["id"]) and places[room["id"]]["phrase"] == "Lobby"
    other.store.close()


@sc("SC-060-04")
def test_the_answer_is_one_moment(client, world, monkeypatch):
    """A save that lands while it's being read is all in it or not at all."""
    real, late = world.store.commits_since, []

    def commits_since(sha):
        out = real(sha)
        t = threading.Thread(target=lambda: late.append(world.create_location({"name": "Late", "kind": "room", "parent": "home"})))
        t.start(), t.join(20)
        return out
    before = copy_of(client)["head"]
    monkeypatch.setattr(world.store, "commits_since", commits_since)
    first = client.get("/api/changes", params={"since": before}).json()
    monkeypatch.undo()
    assert late and first["head"] == before and first["places"] is None
    assert late[0]["id"] in {p["id"] for p in client.get("/api/changes", params={"since": first["head"]}).json()["places"]}


# ── both sides changed it ───────────────────────────────────────────────────
@sc("SC-060-06")
def test_an_edit_cannot_quietly_undo_someone_elses(client, world):
    edit = lambda op=None, **body: client.patch("/api/items/wallet", json=body, headers={OP: op} if op else {})      # noqa: E731
    was = {k: next(i for i in copy_of(client)["items"] if i["id"] == "wallet")[k] for k in ("notes", "brand", "tags")}
    client.patch("/api/items/wallet", json={"notes": "in the drawer", "tags": ["Black"]})                           # someone else
    ok = edit(brand="Other", was={"brand": was["brand"]})                                 # another field: both are kept
    assert ok.status_code == 200 and (ok.json()["brand"], ok.json()["notes"]) == ("Other", "in the drawer")
    before = commits(world)
    clash = edit(A, notes="lost it", brand="Third", was={"notes": was["notes"], "brand": "Other"})
    assert (clash.status_code, clash.json()["error"]) == (409, "changed_since") and commits(world) == before
    assert clash.json()["fields"] == {"notes": {"now": "in the drawer", "yours": "lost it"}}
    phone_api.ChangedSince.model_validate(clash.json())
    assert edit(notes=" in the drawer", tags=["black "], was=was).json()["commit"] is None            # you both wrote the same
    assert edit(A, notes="lost it", was={"notes": "in the drawer"}).json()["notes"] == "lost it"      # you chose yours


@sc("SC-060-06")
def test_two_edits_queued_on_one_phone_follow_each_other(client, world, tmp_path):
    was = next(i for i in copy_of(client)["items"] if i["id"] == "wallet")["notes"]
    world.archive_history(tmp_path / "old.bundle", squash=True)                                       # it needs no history
    for op, new, old in ((A, "one", was), (B, "two", "one"), (C, "", "two")):
        assert client.patch("/api/items/wallet", json={"notes": new, "was": {"notes": old}}, headers={OP: op}).status_code == 200
    assert not world.store.item("wallet")["notes"]


@sc("SC-060-06")
def test_what_happened_last_is_where_a_thing_is(client, world):
    """Changes from a phone arrive late. When they happened comes along, for every call it can queue."""
    late, early = (iso(now() + timedelta(minutes=m)) for m in (-1, -2))        # after everything in the sample, whatever the day
    see(client, None, location="office", seen_at=late)
    lid = client.get("/api/lists").json()[0]["id"]
    client.patch(f"/api/lists/{lid}", json={"items": ["wallet"], "target": "bag"})
    sent = [("/api/sightings", {"item": "wallet", "location": "bag", "seen_at": early}),
            ("/api/sightings/bulk", {"items": ["wallet"], "location": "bag", "seen_at": early}),
            (f"/api/lists/{lid}/pack", {"items": ["wallet"], "at": early})]
    for path, body in sent:
        assert client.post(path, json=body).status_code == 201, path
        assert client.post(path, json=body | {"when": early}).status_code == 422, path                # not quietly ignored
    assert world.store.item("wallet")["last_seen"]["location"] == "office"
    assert [s["seen_at"] for s in world.sightings("wallet")].count(early) == 3


# ── the published description ───────────────────────────────────────────────
@sc("SC-060-07")
def test_the_published_description_is_what_the_code_does(client):
    assert phone_api.FILE.read_text(encoding="utf-8") == phone_api.text(client.app), \
        "The phone's API changed. If a phone that's already installed still works with it, run `uv run python -m lastseen.phone_api`."


@sc("SC-060-07")
def test_real_answers_match_it(client):
    computer, code = client, client.post("/api/devices/code").json()["code"]
    phone = TestClient(computer.app, base_url="http://testserver", headers={"X-Lastseen": "1"})
    paired = phone.post("/api/devices/pair", json={"code": code, "name": "Pixel", "app": True}).json()
    phone.headers["Authorization"] = f"Bearer {paired['key']}"
    phone.cookies.clear()
    answers = {("/api/devices/pair", "post"): paired}
    rid, lid = computer.get("/api/routines").json()[0]["id"], computer.get("/api/lists").json()[0]["id"]
    tries = [("/api/health", "get", {}), ("/api/changes", "get", {}), ("/api/search", "get", {"params": {"q": "wallet"}}),
             ("/api/quick", "post", {"json": {"text": "keys in the bag"}}),
             ("/api/quick", "post", {"json": {"text": "what is this"}}),
             ("/api/quick", "post", {"json": {"text": "keys in the bag", "apply": True}, "headers": {OP: A}}),
             ("/api/items", "post", {"json": {"name": "Umbrella"}}), ("/api/items/{iid}", "get", {}),
             ("/api/items/{iid}", "patch", {"json": {"notes": "x"}}), ("/api/items/{iid}", "patch", {"json": {"notes": "x"}}),
             ("/api/sightings", "post", {"json": {"item": "wallet", "location": "office"}}),
             ("/api/sightings/bulk", "post", {"json": {"items": ["wallet"], "location": "bag"}}),
             ("/api/checks", "post", {"json": {"item": "wallet", "location": "bag"}}),
             ("/api/lists/{lid}/pack", "post", {"params": {"all": 1}}), ("/api/routines/{rid}/run", "post", {})]
    for path, method, how in tries:
        r = phone.request(method, path.format(iid="wallet", lid=lid, rid=rid), **how)
        assert r.status_code < 300, (path, r.text)
        answers[(path, method)] = r.json()
        phone_api.CALLS[(path, method)][0].model_validate(r.json())
    rooms = {"places": [{"key": "a", "name": "Loft", "kind": "room", "parent": "home"}, {"key": "b", "name": "Shelf", "kind": "zone", "parent": "a"}]}
    made = [phone.post("/api/setup/places", json=rooms) for _ in range(2)]
    assert [r.status_code for r in made] == [201, 201] and made[0].json()["ids"] == made[1].json()["ids"]      # sending it twice is harmless
    answers[("/api/setup/places", "post")] = phone_api.PlacesSaved.model_validate(made[0].json())
    picture = io.BytesIO()
    Image.new("RGB", (300, 300), "white").save(picture, "PNG")
    cut = phone.post("/api/closet/digitise", files={"file": ("tee.png", picture.getvalue(), "image/png")})
    assert cut.status_code == 201, cut.text
    answers[("/api/closet/digitise", "post")] = phone_api.Digitised.model_validate(cut.json())
    sha = answers[("/api/sightings", "post")]["commit"]
    phone_api.Saved.model_validate(phone.post(f"/api/commits/{sha}/undo").json())
    phone_api.Paired.model_validate(paired)
    phone_api.AlreadySaved.model_validate(
        phone.post("/api/quick", json={"text": "keys in the bag", "apply": True}, headers={OP: A}).json())
    first = phone_api.describe(client.app)["paths"]["/api/sightings"]["post"]["responses"]["200"]
    assert first["content"]["application/json"]["schema"]["anyOf"][0]["$ref"].endswith("AlreadySaved")       # or a reader takes it for Saved
    phone_api.Failed.model_validate(phone.get("/api/items/none").json())
    assert set(phone_api.CALLS) - set(answers) == {("/api/commits/{sha}/undo", "post"), ("/api/photos", "post"),
                                                   ("/api/photos/{sha}", "get")}
