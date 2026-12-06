"""Spec 049: history you can read as git and mine as data. Commit trailers that say where, when and which routine; a
commit index with when it happened (weekday, hour), the routine, the way back and every move; filters on them; the
git message of each change; and the whole history as JSON lines."""
import json
from datetime import timedelta

import pytest

from lastseen.util import now
from lastseen.worldrepo import record_facts, split_message

from .conftest import build_room, git

sc = pytest.mark.scenario


@sc("SC-049-01")
def test_new_commits_say_where_when_and_which_routine_in_their_trailers(sample):
    out = sample.run_routine("gym", {})
    msg = git(sample, "show", "-s", "--format=%B", out["commit"])
    _, _, t = split_message(msg)
    ev = sample.store.event(out["id"])
    assert t["Kind"] == "event" and t["Event"] == ev["id"] and t["Routine"] == "gym"
    assert t["Places"] == "gym" and t["When"] == ev["at"]
    back = sample.return_event(out["id"], {})
    _, _, tb = split_message(git(sample, "show", "-s", "--format=%B", back["commit"]))
    assert tb["Returns"] == ev["id"] and "Routine" not in tb
    # git alone can read them
    whens = git(sample, "log", "-2", "--format=%(trailers:key=When,valueonly)").split()
    assert whens[1] == ev["at"]
    # a line imported from a journal happened at its own time, whenever it was committed
    t0 = (now() - timedelta(hours=5)).replace(second=0)
    sha = sample.journal_apply(f"- {t0:%Y-%m-%d %H:%M} · put water bottle in the car")["applied"][0]["commit"]
    _, _, tj = split_message(git(sample, "show", "-s", "--format=%B", sha))
    assert tj["When"].startswith(t0.strftime("%Y-%m-%dT%H:%M")) and tj["Places"] == "car"


@sc("SC-049-02")
def test_the_commit_index_knows_when_things_happened_for_old_and_new_commits(sample):
    rows = sample.store.commits(limit=10_000)
    events = [r for r in rows if r["kind"] == "event" and not r["returns"]]
    assert events and all(r["routine"] for r in events)                     # the seed's routine runs
    e = events[0]
    ev = sample.store.event(e["event"])
    assert e["happened_at"] == ev["at"] and e["moves"] and {m["item"] for m in e["moves"]} == set(e["items"])
    from lastseen.util import parse_dt
    local = parse_dt(ev["at"]).astimezone()
    assert (e["weekday"], e["hour"]) == (local.weekday(), local.hour)
    backs = [r for r in rows if r["returns"]]
    assert backs and all(sample.store.event(r["returns"]) for r in backs)
    # a commit made without the new trailers (an older lastseen) gets the same facts from its patch
    world_sha = sample.record_sighting({"item": "wallet", "location": "bag"})["commit"]
    assert sample.store.commit(world_sha)["moves"] == [{"item": "wallet", "to": "bag"}]
    before = sample.store.snapshot()
    sample.rebuild()
    assert sample.store.snapshot() == before
    assert record_facts([{"retracts": "s_1", "recorded_at": "2026-10-01T10:00:00+00:00"}])["when"] is None


@sc("SC-049-03")
def test_history_filters_by_weekday_routine_and_journal(client):
    world = client.app.state.world
    gym = client.get("/api/commits?routine=gym&limit=200").json()["commits"]
    assert gym and all(c["routine"] == "gym" for c in gym)
    day = gym[0]["weekday"]
    name = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][day]
    same = client.get(f"/api/commits?weekday={name}&limit=200").json()["commits"]
    assert same and all(c["weekday"] == day for c in same)
    assert client.get("/api/commits?weekday=Funday").status_code == 422
    assert client.get("/api/commits?via=robot").status_code == 422
    assert client.get("/api/commits?routine=nope").status_code == 404
    t0 = (now() - timedelta(hours=2)).replace(second=0)
    world.journal_apply(f"- {t0:%Y-%m-%d %H:%M} · put water bottle in the car")
    mine = client.get("/api/commits?via=journal").json()["commits"]
    assert len(mine) == 1 and mine[0]["via"].startswith("journal ")


@sc("SC-049-04")
def test_a_commit_shows_its_git_message_and_links_an_outing_and_its_way_back(sample):
    out = sample.run_routine("gym", {})
    back = sample.return_event(out["id"], {})
    d = sample.commit_detail(out["commit"])
    assert d["message"].startswith("event: ") and ["Routine", "gym"] in d["trailers"]
    assert d["git_show"] == f"git -C data/world show {out['commit'][:7]}"
    assert d["way_back_commit"] == back["commit"] and d["returns_commit"] is None
    b = sample.commit_detail(back["commit"])
    assert b["returns_commit"] == out["commit"]
    files = {c["path"] for c in d["changes"]}
    assert any(f.startswith("events/") for f in files) and any(f.startswith("sightings/") for f in files)
    assert sum(1 for f in files if f.startswith("items/")) == len(out["moves"])       # one blob per object


@sc("SC-049-05")
def test_the_mining_log_has_every_commit_with_moves_replayed(world, tmp_path):
    ids = build_room(world)
    w = world.create_item({"name": "Wallet"})["id"]
    world.record_sighting({"item": w, "location": ids["shelf"]})
    s2 = world.record_sighting({"item": w, "location": ids["bag"]})["commit"]
    world.undo_commit(s2)                                                     # undone: the wallet is on the shelf
    world.record_sighting({"item": w, "location": ids["ntop"]})
    rows = list(world.commit_log())
    assert [r["sha"] for r in rows] == git(world, "rev-list", "--reverse", "HEAD").split()
    assert all(rows[i]["parent"] == rows[i - 1]["sha"] for i in range(1, len(rows))) and rows[0]["parent"] is None
    moves = [m for r in rows for m in r["moves"]]
    assert moves == [{"item": w, "from": None, "to": ids["shelf"]}, {"item": w, "from": ids["shelf"], "to": ids["bag"]},
                     {"item": w, "from": ids["shelf"], "to": ids["ntop"]}]
    bag = next(r for r in rows if r["sha"] == s2)
    assert bag["undone_by"] and bag["weekday"] in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    undo = next(r for r in rows if r["undoes"] == s2)
    assert undo["verb"] == "undo seen" and undo["moves"] == []


@sc("SC-049-05")
def test_the_log_downloads_and_the_cli_writes_it(client, tmp_path, monkeypatch):
    res = client.get("/api/commits/log.jsonl")
    assert res.status_code == 200 and res.headers["content-type"].startswith("application/x-ndjson")
    assert "lastseen-log-" in res.headers["content-disposition"]
    rows = [json.loads(l) for l in res.text.splitlines()]
    assert len(rows) == client.get("/api/summary").json()["commits"]
    assert any(r["kind"] == "event" and r["routine"] and r["moves"] for r in rows)
    from lastseen.cli import main
    out = tmp_path / "log.jsonl"
    monkeypatch.setenv("LASTSEEN_DATA", str(client.app.state.world.data_dir))
    main(["log", "--out", str(out)])
    assert len(out.read_text().splitlines()) == len(rows)
