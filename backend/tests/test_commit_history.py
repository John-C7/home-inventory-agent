"""Spec 020: commit history you can read. Structured messages, a commit index in the projection,
filters, per-object changes, time travel and an activity strip."""
import pytest

from .conftest import build_room, git
from lastseen.service import World
from lastseen.store import SCHEMA_VERSION


def two_items(world):
    ids = build_room(world)
    w = world.create_item({"name": "Wallet"})["id"]
    k = world.create_item({"name": "House keys"})["id"]
    world.record_sighting({"item": w, "location": ids["shelf"]})
    return ids, w, k


@pytest.mark.scenario("SC-020-01")
def test_commit_messages_have_a_body_per_object_and_trailers(world):
    ids, w, k = two_items(world)
    single = git(world, "log", "-1", "--format=%B")
    assert single.startswith("seen: Wallet @ Room 1 / Desk / Top shelf\n\nKind: move\nItems: wallet")
    sha = world.record_bulk({"items": [w, k], "location": ids["bag"]})["commit"]
    msg = git(world, "show", "-s", "--format=%B", sha)
    subject, body, trailers = msg.strip().split("\n\n")
    assert subject == "moved 2 items → Bag"
    assert body.splitlines() == ["- Wallet: Room 1 / Desk / Top shelf → Bag", "- House keys: never seen → Bag"]
    lines = trailers.splitlines()                      # spec 049 adds Places and When after Items
    assert lines[:3] == ["Kind: move", "Items: house-keys, wallet", f"Places: {ids['bag']}"] and lines[3].startswith("When: ")
    kinds = git(world, "log", "--format=%(trailers:key=Kind,valueonly)").split()
    assert kinds[:3] == ["move", "move", "catalogue"] and kinds[-1] == "system"   # git itself can read them


@pytest.mark.scenario("SC-020-02")
def test_the_commit_index_covers_every_commit_and_rebuilds(sample):
    shas = git(sample, "rev-list", "HEAD").split()
    rows = sample.store.commits(limit=10_000)
    assert [r["sha"] for r in rows] == shas                                  # newest first, nothing missing
    use = next(r for r in rows if r["kind"] == "use" and r["subject"].startswith("used:"))
    assert use["items"] and use["files"][0].startswith("uses/")               # items from the records it appended
    event = next(r for r in rows if r["kind"] == "event")
    assert event["event"].startswith("e_") and len(event["items"]) >= 3
    before = sample.store.snapshot()
    sample.rebuild()
    assert sample.store.snapshot() == before


@pytest.mark.scenario("SC-020-02")
def test_old_commits_without_trailers_get_a_kind_and_old_databases_rebuild(world, tmp_path):
    ids, w, _ = two_items(world)
    world.repo.git("commit", "-q", "--allow-empty", "-m", "seen: Wallet @ Bag")    # an iteration-1 commit
    world.store.set_meta("schema", "1")
    path = world.data_dir
    world.store.conn.close()
    again = World(path)                                                      # schema changed → rebuild
    assert again.store.get_meta("schema") == SCHEMA_VERSION
    top = again.store.commits(limit=1)[0]
    assert top["subject"] == "seen: Wallet @ Bag" and top["kind"] == "move" and top["items"] == []


@pytest.mark.scenario("SC-020-03")
def test_history_filters_and_pages(sample):
    wallet = sample.commits(item="wallet", limit=200)["commits"]
    assert wallet and all("wallet" in c["items"] for c in wallet)
    assert any(c["kind"] == "event" for c in wallet) and any(c["kind"] == "move" for c in wallet)
    events = sample.commits(kind="event")["commits"]
    assert events and {c["kind"] for c in events} == {"event"} and all(c["event_title"] for c in events)
    bag = sample.locations["bag"]["id"]
    assert all(bag in c["places"] for c in sample.commits(place=bag)["commits"])
    assert all("Gym" in c["subject"] or "Gym" in c["body"] for c in sample.commits(q="Gym")["commits"])
    day = events[0]["day"]
    assert all(c["day"] == day for c in sample.commits(day=day)["commits"])
    page1 = sample.commits(limit=20)
    page2 = sample.commits(limit=20, before=page1["next"])
    seen = [c["sha"] for c in page1["commits"] + page2["commits"]]
    assert len(set(seen)) == 40 and seen == git(sample, "rev-list", "-n40", "HEAD").split()
    assert sum(page1["counts"].values()) == len(git(sample, "rev-list", "HEAD").split())


@pytest.mark.scenario("SC-020-03")
def test_history_api(client):
    res = client.get("/api/commits", params={"kind": "event,move", "limit": 5})
    assert res.status_code == 200 and len(res.json()["commits"]) == 5
    assert {c["kind"] for c in res.json()["commits"]} <= {"event", "move"}
    assert client.get("/api/commits", params={"kind": "nonsense"}).json()["error"] == "validation_error"
    assert client.get("/api/commits/0000000").status_code == 404
    assert client.get("/api/commits/not-a-sha").status_code == 404


@pytest.mark.scenario("SC-020-04")
def test_one_commit_per_object(world):
    ids, w, k = two_items(world)
    sha = world.create_event({"title": "Office", "place": ids["bag"], "items": [w, k]})["commit"]
    d = world.commit_detail(sha[:7])
    assert d["sha"] == sha and d["kind"] == "event" and d["event_detail"]["title"] == "Office"
    items = {c["id"]: c for c in d["changes"] if c["object"] == "item"}
    assert items[w]["change"] == "moved" and items[w]["from"]["phrase"] == "Room 1 / Desk / Top shelf"
    assert items[w]["to"]["id"] == ids["bag"] and items[k]["from"] is None
    assert items[w]["blob_after"] == git(world, "rev-parse", f"{sha}:items/{w}.yaml").strip()
    assert items[w]["blob_before"] == git(world, "rev-parse", f"{sha}^:items/{w}.yaml").strip()
    logs = {c["log"]: c for c in d["changes"] if c["object"] == "log"}
    assert logs["sightings"]["added"] == 2 and logs["events"]["lines"] == ["Office (2 items)"]
    world.update_item(w, {"brand": "Bellroy"})
    edit = git(world, "rev-parse", "HEAD").strip()
    (change,) = world.commit_detail(edit)["changes"]
    assert change["change"] == "edited" and change["fields"] == ["brand"]
    world.save_plan({ids["room"]: {"x": 0, "y": 0, "w": 4, "d": 3}})
    (plan,) = world.commit_detail(git(world, "rev-parse", "HEAD").strip())["changes"]
    assert plan["object"] == "list" and plan["changed"] == [{"id": ids["room"], "name": "Room 1", "fields": ["geometry"]}]


@pytest.mark.scenario("SC-020-05")
def test_time_travel_shows_where_everything_was(world):
    ids, w, k = two_items(world)
    then = git(world, "rev-parse", "HEAD").strip()
    world.record_sighting({"item": w, "location": ids["ntop"]})
    view = world.world_at(then)
    rows = {r["item"]["id"]: r for r in view["items"]}
    assert rows[w]["then"]["phrase"] == "Room 1 / Desk / Top shelf" and rows[w]["now"]["location"] == ids["ntop"]
    assert rows[w]["moved_since"] is True and rows[k]["then"] is None
    assert view["moved_since"] == 1 and view["total"] == 2 and view["items"][0]["item"]["id"] == w


@pytest.mark.scenario("SC-020-06")
def test_activity_counts_commits_per_day(sample):
    act = sample.activity(30)
    assert len(act["days"]) == 30 and len(act["total"]) == 30
    in_window = [c for c in sample.store.commits(limit=10_000) if c["day"] >= act["days"][0]]
    assert sum(act["total"]) == len(in_window)
    assert sum(sum(v) for v in act["by_kind"].values()) == len(in_window) and "event" in act["by_kind"]


@pytest.mark.scenario("SC-020-07")
def test_item_versions_name_the_event_that_moved_them(world):
    ids, w, _ = two_items(world)
    world.create_event({"title": "Gym", "place": ids["bag"], "items": [w]})
    top = world.versions(w)[0]
    assert top["kind"] == "event" and top["event"]["title"] == "Gym" and top["change"] == "moved"
