"""Spec 040: hardening. Concurrency, validation, clear errors, crash recovery, schema rebuilds,
the way back, deleting places, and names in any script."""
import io
import json
import sqlite3
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from .conftest import app_client, build_room, git
from lastseen import store as store_module
from lastseen.api import create_app
from lastseen.errors import DomainError
from lastseen.service import World
from lastseen.util import fold, iso, now, slugify

sc = pytest.mark.scenario


def head(world) -> str:
    return git(world, "rev-parse", "HEAD").strip()


def count(world) -> int:
    return int(git(world, "rev-list", "--count", "HEAD"))


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (120, 90, 60)).save(buf, format="JPEG")
    return buf.getvalue()


# ── B-12 ────────────────────────────────────────────────────────────────────
@sc("SC-040-01")
def test_an_old_projection_missing_a_column_is_rebuilt(tmp_path):
    data = tmp_path / "data"
    world = World(data)
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    world.record_sighting({"item": "wallet", "location": ids["shelf"]})
    expected = world.store.snapshot()
    world.store.conn.close()

    db = sqlite3.connect(data / "lastseen.db")              # an older version's database: no version_blob
    db.executescript("DROP TABLE items; CREATE TABLE items (id TEXT PRIMARY KEY, doc TEXT NOT NULL,"
                     " category TEXT, last_location TEXT, last_at TEXT, archived INTEGER NOT NULL DEFAULT 0,"
                     " version_commit TEXT); UPDATE meta SET value='2' WHERE key='schema';")
    db.commit()
    db.close()

    again = World(data)
    cols = {r["name"] for r in again.store.conn.execute("PRAGMA table_info(items)").fetchall()}
    assert "version_blob" in cols
    assert again.store.get_meta("schema") == store_module.SCHEMA_VERSION
    assert again.store.snapshot() == expected
    assert again.item_detail("wallet")["version"]["blob"]


@sc("SC-040-01")
def test_a_database_without_a_schema_version_is_rebuilt_too(tmp_path):
    data = tmp_path / "data"
    World(data).store.conn.close()
    db = sqlite3.connect(data / "lastseen.db")
    db.executescript("DELETE FROM meta; DROP TABLE commits; CREATE TABLE commits (sha TEXT PRIMARY KEY);")
    db.commit()
    db.close()
    again = World(data)
    assert again.store.get_meta("schema") == store_module.SCHEMA_VERSION
    assert again.store.commits(limit=5)                                  # the commit index has its columns


# ── B-01 ────────────────────────────────────────────────────────────────────
@sc("SC-040-02")
def test_a_sighting_and_an_edit_at_the_same_moment_both_land(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    errors: list[Exception] = []
    last_sighting: list[str] = []

    def sightings():
        try:
            for i in range(25):
                where = ids["shelf"] if i % 2 else ids["ntop"]
                last_sighting.append(world.record_sighting({"item": "wallet", "location": where})["sighting"]["id"])
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def edits():
        try:
            for i in range(25):
                world.update_item("wallet", {"notes": f"edit {i}"})
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=sightings), threading.Thread(target=edits)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    doc = world.item_detail("wallet")
    assert doc["notes"] == "edit 24"
    assert doc["last_seen"]["sighting"] == last_sighting[-1]
    in_git = git(world, "show", "HEAD:items/wallet.yaml")
    assert "notes: edit 24" in in_git and last_sighting[-1] in in_git
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before


@sc("SC-040-02")
def test_a_sighting_never_undoes_an_archive(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    world.record_sighting({"item": "wallet", "location": ids["shelf"]})
    item = world._item("wallet")                                # read before the archive, as a slow request would
    world.archive_item("wallet")
    rec = {"id": "s_20260101T000000_abcdef", "item": "wallet", "location": ids["ntop"], "seen_at": iso(now()),
           "recorded_at": iso(now()), "source": "manual", "confidence": 1.0, "note": "", "photo": None}
    with world.saving():
        world._write_sightings([(rec, item)], "seen: Wallet @ Nightstand")
    assert world.store.item("wallet")["archived"] is True
    assert "archived: true" in git(world, "show", "HEAD:items/wallet.yaml")


# ── B-02 ────────────────────────────────────────────────────────────────────
@sc("SC-040-03")
def test_places_and_categories_created_at_the_same_moment_all_land(world):
    errors: list[Exception] = []
    barrier = threading.Barrier(16)

    def room(i):
        try:
            barrier.wait()
            world.create_location({"name": f"Room {i}", "kind": "room", "parent": "home"})
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def category(i):
        try:
            barrier.wait()
            world.create_category({"name": f"Thing {i}", "parent": "other"})
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=room, args=(i,)) for i in range(8)]
    threads += [threading.Thread(target=category, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    data = world.data_dir
    world.store.conn.close()
    again = World(data)
    assert {f"room-{i}" for i in range(8)} <= set(again.locations)
    assert {f"thing-{i}" for i in range(8)} <= set(again.categories)
    assert "room-7" in git(again, "show", "HEAD:locations.yaml") or "room-0" in git(again, "show", "HEAD:locations.yaml")
    assert sum(1 for l in again.locations.values() if l["kind"] == "room") == 8


@sc("SC-040-03")
def test_lists_outfits_and_routines_created_at_once_all_land(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    errors: list[Exception] = []

    def make(i):
        try:
            world.create_list({"name": f"List {i}", "items": ["wallet"]})
            world.create_routine({"name": f"Routine {i}", "place": ids["bag"], "items": [{"item": "wallet"}]})
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=make, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert len(world.lists) == 6 and len(world.routines) == 6
    assert len(world.repo.read_yaml("lists.yaml")) == 6 and len(world.repo.read_yaml("routines.yaml")) == 6


# ── B-03 ────────────────────────────────────────────────────────────────────
@sc("SC-040-04")
@pytest.mark.parametrize("body", [{"search_recall": "abc"}, {"search_recall": 2.5}, {"search_recall": -0.1},
                                  {"stickiness_hours": 0}, {"stickiness_hours": 9000},
                                  {"wash_after_wears": 1.5}, {"slot": "hat"}])
def test_out_of_range_category_edits_are_refused(client, body):
    world = client.app.state.world
    before = head(world)
    r = client.patch("/api/categories/keys-access", json=body)
    assert (r.status_code, r.json()["error"]) == (422, "validation_error")
    assert head(world) == before
    assert client.get("/api/items/house-keys").status_code == 200


@sc("SC-040-04")
@pytest.mark.parametrize("body", [{"search_cost_s": 0}, {"search_cost_s": 1.5}, {"search_cost_s": "fast"},
                                  {"search_cost_s": 4000}])
def test_out_of_range_place_edits_are_refused(client, body):
    world = client.app.state.world
    before = head(world)
    r = client.patch("/api/locations/hall", json=body)
    assert (r.status_code, r.json()["error"]) == (422, "validation_error")
    assert r.json()["fields"][0]["field"] == "search_cost_s"
    assert head(world) == before


@sc("SC-040-04")
def test_null_still_clears_a_value_and_good_values_save(client):
    assert client.patch("/api/categories/keys-access", json={"search_recall": 0.4}).json()["search_recall"] == 0.4
    assert client.patch("/api/categories/keys-access", json={"search_recall": None}).json()["search_recall"] is None
    assert client.patch("/api/locations/hall", json={"search_cost_s": 30}).json()["search_cost_s"] == 30
    assert client.patch("/api/locations/hall", json={"search_cost_s": None}).json()["search_cost_s"] is None


@sc("SC-040-04")
def test_the_service_refuses_the_same_values(world):
    ids = build_room(world)
    before = head(world)
    for patch in ({"search_recall": "abc"}, {"search_recall": 2.5}, {"stickiness_hours": -1},
                  {"stickiness_hours": True}):
        with pytest.raises(DomainError) as err:
            world.update_category("keys-access", patch)
        assert err.value.code == "validation_error"
    for patch in ({"search_cost_s": 0}, {"search_cost_s": "fast"}, {"search_cost_s": 2.5}):
        with pytest.raises(DomainError):
            world.update_location(ids["room"], patch)
    with pytest.raises(DomainError):
        world.create_location({"name": "Loft", "kind": "room", "search_cost_s": 0})
    with pytest.raises(DomainError):
        world.create_category({"name": "Odd", "search_recall": 3})
    assert head(world) == before


@sc("SC-040-05")
@pytest.mark.parametrize("path, body", [("/api/items/wallet", {"tags": "keys"}),
                                        ("/api/items/wallet", {"importance": "urgent"}),
                                        ("/api/items/wallet", {"archived": "maybe"}),
                                        ("/api/lists/leaving-the-house", {"items": 5}),
                                        ("/api/outfits/office-blue", {"seasons": "summer"})])
def test_item_list_and_outfit_edits_are_typed(client, path, body):
    world = client.app.state.world
    before = head(world)
    r = client.patch(path, json=body)
    assert (r.status_code, r.json()["error"]) == (422, "validation_error"), r.json()
    assert head(world) == before


@sc("SC-040-05")
def test_a_partial_item_edit_still_works(client):
    r = client.patch("/api/items/wallet", json={"notes": "  the brown one "})
    assert r.status_code == 200 and r.json()["notes"] == "the brown one"
    assert r.json()["brand"] == "Bellroy"


# ── B-04 ────────────────────────────────────────────────────────────────────
@sc("SC-040-06")
@pytest.mark.parametrize("path, body, field", [
    ("/api/sightings", {"item": "wallet", "location": "hall", "seen_at": "yesterday"}, "seen_at"),
    ("/api/checks", {"item": "wallet", "location": "hall", "checked_at": "soon"}, "checked_at"),
    ("/api/uses", {"items": ["wallet"], "used_at": "2026-13-40"}, "used_at"),
    ("/api/laundry", {"items": ["wallet"], "washed_at": "x"}, "washed_at"),
    ("/api/events", {"title": "Out", "place": "car", "items": ["wallet"], "at": "noon"}, "at"),
])
def test_a_malformed_time_is_a_clear_422(client, path, body, field):
    world = client.app.state.world
    before = head(world)
    r = client.post(path, json=body)
    assert r.status_code == 422 and r.headers["content-type"].startswith("application/json")
    assert r.json()["error"] == "validation_error"
    assert r.json()["detail"].startswith(f"{field} is an ISO date-time like 2026-10-01T08:15")
    assert head(world) == before


@sc("SC-040-06")
def test_malformed_times_in_reads_and_the_way_back(client):
    assert client.get("/api/events/suggest", params={"at": "teatime"}).status_code == 422
    ev = client.get("/api/events").json()[0]
    r = client.post(f"/api/events/{ev['id']}/return", json={"at": "later"})
    assert r.status_code in (409, 422) and r.json()["error"] in ("validation_error", "already_returned", "is_a_return")


@sc("SC-040-07")
def test_unknown_routes_and_crashes_answer_in_the_error_shape(tmp_path, sample_template):
    import shutil
    dst = tmp_path / "api"
    shutil.copytree(sample_template, dst)
    app = create_app(dst, web_dist=tmp_path / "no-dist")

    @app.get("/api/boom")
    def boom():
        raise RuntimeError("kaboom")

    client = app_client(app, raise_server_exceptions=False)
    nope = client.get("/api/nope")
    assert (nope.status_code, nope.json()["error"]) == (404, "not_found") and nope.json()["detail"]
    wrong = client.delete("/api/summary")
    assert (wrong.status_code, wrong.json()["error"]) == (405, "method_not_allowed")
    crash = client.get("/api/boom")
    assert crash.status_code == 500
    assert crash.json() == {"error": "internal", "detail": "Something went wrong. Look whether it was saved before you try again."}


# ── B-05 ────────────────────────────────────────────────────────────────────
@sc("SC-040-08")
def test_checks_and_washes_cant_be_in_the_future(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    before = head(world)
    later = iso(now() + timedelta(hours=1))
    with pytest.raises(DomainError) as err:
        world.record_check({"item": "wallet", "location": ids["shelf"], "checked_at": later})
    assert (err.value.code, err.value.detail) == ("validation_error", "checked_at can't be in the future.")
    with pytest.raises(DomainError) as err:
        world.record_washes({"items": ["wallet"], "washed_at": later})
    assert (err.value.code, err.value.detail) == ("validation_error", "washed_at can't be in the future.")
    with pytest.raises(DomainError) as err:
        world.record_check({"item": "wallet", "location": "home"})
    assert (err.value.status, err.value.code) == (422, "too_vague")
    assert head(world) == before
    soon = iso(now() + timedelta(minutes=2))                    # a clock a little ahead is fine
    assert world.record_check({"item": "wallet", "location": ids["shelf"], "checked_at": soon})["commit"]


# ── B-06 ────────────────────────────────────────────────────────────────────
@sc("SC-040-09")
def test_a_half_finished_save_is_set_aside_on_start(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    world.record_sighting({"item": "wallet", "location": ids["shelf"]})
    root = world.repo.root
    log = next((root / "sightings").rglob("*.jsonl"))
    stray = {"id": "s_20260101T000000_000bad", "item": "wallet", "location": ids["ntop"],
             "seen_at": iso(now()), "recorded_at": iso(now()), "source": "manual", "confidence": 1.0,
             "note": "", "photo": None}
    with log.open("a") as fh:
        fh.write(json.dumps(stray, sort_keys=True) + "\n")
    (root / "items" / "ghost.yaml").write_text("id: ghost\nname: Ghost\n")
    data = world.data_dir
    world.store.conn.close()

    again = World(data)
    assert git(again, "status", "--porcelain", "--untracked-files=all").strip() == ""
    saved = list((data / "recovered").rglob("*"))
    names = {p.name for p in saved if p.is_file()}
    assert log.name in names and "ghost.yaml" in names
    copy = next(p for p in saved if p.name == log.name)
    assert "000bad" in copy.read_text()
    assert "000bad" not in log.read_text()
    assert all(s["id"] != stray["id"] for s in again.store.all_sightings())
    sha = again.record_sighting({"item": "wallet", "location": ids["ntop"]})["commit"]
    files = git(again, "show", "--name-only", "--format=", sha).split()
    assert "items/ghost.yaml" not in files
    assert "000bad" not in git(again, "show", sha)


@sc("SC-040-09")
def test_a_clean_tree_is_left_alone(world):
    world.create_item({"name": "Wallet"})
    data = world.data_dir
    world.store.conn.close()
    World(data)
    assert not (data / "recovered").exists()


# ── B-07 ────────────────────────────────────────────────────────────────────
@pytest.fixture
def trip(world):
    ids = build_room(world)
    ids["office"] = world.create_location({"name": "Office", "kind": "virtual", "phrase": "At the office"})["id"]
    for n in ("Wallet", "Laptop"):
        world.create_item({"name": n})
        world.record_sighting({"item": slugify(n), "location": ids["shelf"],
                               "seen_at": iso(now() - timedelta(days=1))})
    return world, ids


@sc("SC-040-10")
def test_saving_an_event_as_a_routine_is_one_commit(trip):
    world, ids = trip
    title = "Going to the office by car for the quarterly planning day at nine"[:63]
    assert len(title) == 63
    before = count(world)
    ev = world.create_event({"title": title, "kind": "trip", "place": ids["office"],
                             "items": ["wallet", "laptop"]}, save_routine=True)
    assert count(world) == before + 1
    files = git(world, "show", "--name-only", "--format=", ev["commit"]).split()
    assert "routines.yaml" in files and any(f.startswith("events/") for f in files)
    rid = ev["routine_created"]
    assert world.routines[rid]["name"] == title[:60].strip()
    assert [r["item"] for r in world.routines[rid]["items"]] == ["wallet", "laptop"]
    assert world.store.get_list("routines") == list(world.routines.values())
    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap


@sc("SC-040-10")
def test_a_refused_event_saves_no_routine(trip):
    world, ids = trip
    before = head(world)
    with pytest.raises(DomainError):
        world.create_event({"title": "Tomorrow", "place": ids["office"], "items": ["wallet"],
                            "at": iso(now() + timedelta(days=1))}, save_routine=True)
    assert head(world) == before and not world.routines


@sc("SC-040-10")
def test_the_api_saves_the_routine_in_the_events_commit(client):
    world = client.app.state.world
    before = count(world)
    body = {"title": "A" * 63, "kind": "errand", "place": "car", "items": ["wallet"], "save_routine": True}
    r = client.post("/api/events", json=body)
    assert r.status_code == 201 and r.json()["routine_created"] in world.routines
    assert count(world) == before + 1
    assert world.routines[r.json()["routine_created"]]["name"] == "A" * 60


# ── B-08 ────────────────────────────────────────────────────────────────────
@sc("SC-040-11")
def test_bringing_things_back_skips_archived_things(trip):
    world, ids = trip
    ev = world.create_event({"title": "Office", "place": ids["office"], "items": ["wallet", "laptop"],
                             "at": iso(now() - timedelta(hours=2))})
    world.archive_item("laptop")
    view = world.event_view(world.store.event(ev["id"]))
    assert view["can_return"] is True
    back = world.return_event(ev["id"], {})
    assert [m["item"] for m in back["moves"]] == ["wallet"]
    assert [s["name"] for s in back["skipped"]] == ["Laptop"]
    assert world.store.item("laptop")["last_seen"]["location"] == ids["office"]


@sc("SC-040-11")
def test_only_archived_things_left_means_nothing_to_bring_back(trip):
    world, ids = trip
    ev = world.create_event({"title": "Office", "place": ids["office"], "items": ["laptop"],
                             "at": iso(now() - timedelta(hours=2))})
    world.archive_item("laptop")
    assert world.event_view(world.store.event(ev["id"]))["can_return"] is False
    with pytest.raises(DomainError) as err:
        world.return_event(ev["id"], {})
    assert err.value.code == "nothing_to_return"
    preview = world.quick("back home")
    assert preview["ready"] is False


@sc("SC-040-11")
def test_typed_back_home_previews_what_will_move(trip):
    world, ids = trip
    world.create_event({"title": "Office", "place": ids["office"], "items": ["wallet", "laptop"],
                        "at": iso(now() - timedelta(hours=2))})
    world.archive_item("laptop")
    preview = world.quick("back home")
    assert preview["item_ids"] == ["wallet"]
    done = world.quick("back home", apply=True)
    assert done["applied"] and world.store.item("wallet")["last_seen"]["location"] == ids["shelf"]


@sc("SC-040-12")
def test_the_way_back_cant_be_before_the_trip(trip):
    world, ids = trip
    ev = world.create_event({"title": "Office", "place": ids["office"], "items": ["wallet"],
                             "at": iso(now() - timedelta(hours=1))})
    before = head(world)
    with pytest.raises(DomainError) as err:
        world.return_event(ev["id"], {"at": iso(now() - timedelta(hours=3))})
    assert (err.value.status, err.value.code, err.value.detail) == (
        422, "validation_error", "The way back can't be before the trip.")
    assert head(world) == before


# ── B-09 ────────────────────────────────────────────────────────────────────
@sc("SC-040-13")
def test_a_place_used_by_a_routine_cant_be_deleted(client):
    world = client.app.state.world
    before = head(world)
    r = client.delete("/api/locations/gym")
    assert (r.status_code, r.json()["error"]) == (409, "location_in_use")
    assert r.json()["routines"] == ["gym"]
    assert "Gym" in r.json()["detail"] and "routine" in r.json()["detail"]
    assert head(world) == before




@sc("SC-040-13")
def test_a_list_target_or_an_archived_things_place_cant_be_deleted(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    world.create_list({"name": "Leaving", "items": ["wallet"], "target": ids["bag"]})
    with pytest.raises(DomainError) as err:
        world.delete_location(ids["bag"])
    assert err.value.extra["lists"] == ["leaving"]
    world.record_sighting({"item": "wallet", "location": ids["ntop"]})
    world.archive_item("wallet")
    with pytest.raises(DomainError) as err:
        world.delete_location(ids["ntop"])
    assert err.value.extra["archived_items"] == ["wallet"]
    assert "archived" in err.value.detail
    world.delete_location(ids["shelf"])                                  # nothing uses it: fine
    assert ids["shelf"] not in world.locations


@sc("SC-040-13")
def test_a_routine_moving_one_thing_to_a_spot_blocks_its_zone(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    world.create_routine({"name": "Tidy", "place": ids["bag"], "items": [{"item": "wallet", "to": ids["shelf"]}]})
    with pytest.raises(DomainError) as err:
        world.delete_location(ids["shelf"])
    assert err.value.extra["routines"] == ["tidy"]


@sc("SC-040-14")
def test_a_thing_last_seen_in_a_place_that_is_gone_says_so(world):
    ids = build_room(world)
    for n in ("Wallet", "Keys"):
        world.create_item({"name": n})
        world.record_sighting({"item": slugify(n), "location": ids["shelf"]})
    locs = [l for l in world.locations.values() if l["id"] != ids["shelf"]]      # data from before the fix
    with world.saving():
        world._write_locations(locs, "place: delete Top shelf")
    detail = world.item_detail("wallet")
    assert detail["status"] == "place_deleted"
    assert [l["location"] for l in detail["likely"]] == ["elsewhere"]
    assert world.search("wallet")["results"][0]["status"] == "place_deleted"
    assert world.place_view(ids["desk"])["id"] == ids["desk"]
    assert world.list_items()
    sha = world.record_bulk({"items": ["wallet", "keys"], "location": ids["ntop"]})["commit"]
    assert "- Wallet: a deleted place → Room 1 / Nightstand / Top" in git(world, "show", "-s", "--format=%B", sha)


# ── B-10 ────────────────────────────────────────────────────────────────────
@sc("SC-040-15")
def test_names_in_any_script_get_their_own_id_and_are_found(world):
    ids = build_room(world)
    names = ["ключи", "钥匙", "चाबी"]
    made = [world.create_item({"name": n})["id"] for n in names]
    assert len(set(made)) == 3
    assert all(m.isascii() and m != "x" for m in made)
    for name, iid in zip(names, made):
        assert world.search(name)["results"][0]["item"]["id"] == iid
    parsed = world.quick(f"used {names[0]}")
    assert parsed["item_ids"] == [made[0]] and parsed["ready"]
    world.record_sighting({"item": made[1], "location": ids["shelf"]})
    assert world.item_detail(made[1])["location"]["id"] == ids["shelf"]


@sc("SC-040-15")
def test_fold_keeps_letters_and_slugs_stay_ascii():
    assert slugify("Schlüssel") == "schlussel"
    assert fold("Schlüssel") == "schlussel"
    assert fold("Ключи!") == "ключи"
    assert fold("café crème") == "cafe creme"
    assert slugify("ключи", "item") == slugify("ключи", "item")             # stable
    assert slugify("ключи", "item") != slugify("钥匙", "item")
    assert slugify("ключи", "item").startswith("item-")
    assert slugify("Room 1") == "room-1"
    assert slugify("!!!", "place").startswith("place-")


@sc("SC-040-15")
def test_places_and_categories_in_any_script(world):
    room = world.create_location({"name": "Кухня", "kind": "room"})["id"]
    other = world.create_location({"name": "厨房", "kind": "room"})["id"]
    assert room != other and room.startswith("place-") and room.isascii()
    cat = world.create_category({"name": "Ключи", "parent": "other"})["id"]
    assert cat.startswith("cat-") and cat.isascii()


# ── found in verification ───────────────────────────────────────────────────
@sc("SC-040-09")
def test_recovery_leaves_the_owners_own_files_alone(world):
    world.create_item({"name": "Wallet"})
    root = world.repo.root
    (root / "NOTES.txt").write_text("v1\n")
    git(world, "add", "NOTES.txt")
    git(world, "commit", "-q", "--no-verify", "-m", "notes")
    (root / "NOTES.txt").write_text("v1\nan edit not committed yet\n")    # a tracked file of the owner's
    with (root / "categories.yaml").open("a") as fh:                       # and a half-finished save
        fh.write("# stray\n")
    data = world.data_dir
    world.store.conn.close()

    again = World(data)
    assert (root / "NOTES.txt").read_text() == "v1\nan edit not committed yet\n"
    assert "# stray" not in (root / "categories.yaml").read_text()
    assert [p.name for p in (data / "recovered").rglob("categories.yaml")] == ["categories.yaml"]
    assert again.repo.dirty_paths() == []


@sc("SC-040-14")
def test_the_answer_and_earlier_places_say_a_deleted_place(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    world.record_sighting({"item": "wallet", "location": ids["shelf"]})
    world.record_sighting({"item": "wallet", "location": ids["ntop"]})
    world.record_sighting({"item": "wallet", "location": ids["bag"]})
    locs = [l for l in world.locations.values() if l["id"] not in (ids["ntop"], ids["bag"])]
    with world.saving():
        world._write_locations(locs, "place: delete Top and Bag")
    hit = world.search("wallet")["results"][0]
    assert hit["answer"].startswith("Location: a deleted place · Last seen:")
    assert hit["location"]["phrase"] == "a deleted place"
    assert [p["phrase"] for p in world.item_detail("wallet")["previous"]][:1] == ["a deleted place"]
    assert all(ids["ntop"] not in s["phrase"] for s in world.sightings("wallet"))


@sc("SC-040-17")
def test_a_double_tap_on_bring_back_records_one_way_back(trip):
    world, ids = trip
    ev = world.create_event({"title": "Office", "place": ids["office"], "items": ["wallet", "laptop"],
                             "at": iso(now() - timedelta(hours=2))})
    before = count(world)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def tap():
        barrier.wait()
        try:
            world.return_event(ev["id"], {})
            outcomes.append("ok")
        except DomainError as exc:
            outcomes.append(exc.code)

    threads = [threading.Thread(target=tap) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["already_returned", "ok"]
    assert count(world) == before + 1
    assert len([e for e in world.store.events() if e.get("returns") == ev["id"]]) == 1


@sc("SC-040-17")
def test_a_double_tap_on_undo_records_one_retraction(world):
    world.create_item({"name": "Watch"})
    use = world.record_uses({"items": ["watch"]})["uses"][0]["id"]
    before = count(world)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def tap():
        barrier.wait()
        try:
            world.retract_use(use)
            outcomes.append("ok")
        except DomainError as exc:
            outcomes.append(exc.code)

    threads = [threading.Thread(target=tap) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["already_undone", "ok"]
    assert count(world) == before + 1


@sc("SC-040-06")
def test_a_malformed_way_back_time_is_a_clear_422(client):
    world = client.app.state.world
    made = client.post("/api/events", json={"title": "Out", "place": "car", "items": ["wallet"],
                                            "at": iso(now() - timedelta(hours=1))})
    assert made.status_code == 201, made.json()
    before = head(world)
    r = client.post(f"/api/events/{made.json()['id']}/return", json={"at": "later"})
    assert (r.status_code, r.json()["error"]) == (422, "validation_error")
    assert r.json()["detail"] == "at is an ISO date-time like 2026-10-01T08:15."
    assert head(world) == before


@sc("SC-040-05")
def test_archived_null_doesnt_bring_an_archived_thing_back(client):
    world = client.app.state.world
    client.delete("/api/items/wallet")
    r = client.patch("/api/items/wallet", json={"archived": None, "notes": "kept"})
    assert r.status_code == 200 and r.json()["archived"] is True


# ── B-11 ────────────────────────────────────────────────────────────────────
@sc("SC-040-18")
def test_a_write_from_another_site_is_refused(client):
    world = client.app.state.world
    before, blobs = head(world), sorted(world.blobs.rglob("*.jpg"))
    page = TestClient(client.app, base_url="http://127.0.0.1")                       # what a page on another site can send: no header
    run = page.post("/api/routines/gym/run", headers={"Origin": "https://evil.example"})
    assert (run.status_code, run.json()["error"]) == (403, "forbidden_origin")
    assert run.json()["detail"] == "Changes have to come from the lastseen app. If you are in it, reload the page."
    upload = page.post("/api/photos", files={"file": ("a.jpg", jpeg(), "image/jpeg")})
    assert (upload.status_code, upload.json()["error"]) == (403, "forbidden_origin")
    assert page.delete("/api/items/wallet").status_code == 403
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"},
                    {"Origin": "http://127.0.0.1.evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
        r = client.post("/api/routines/gym/run", headers=headers)        # the header, but from elsewhere
        assert (r.status_code, r.json()["error"]) == (403, "forbidden_origin"), headers
    assert head(world) == before and sorted(world.blobs.rglob("*.jpg")) == blobs   # not even a photo stored
    assert page.get("/api/summary").status_code == 200                   # reads never need the header
    assert client.post("/api/routines/gym/run").status_code == 201       # the app, no Origin (CLI, tests)
    own = client.post("/api/photos", files={"file": ("a.jpg", jpeg(), "image/jpeg")},
                      headers={"Origin": "http://127.0.0.1", "Sec-Fetch-Site": "same-origin"})
    assert own.status_code == 201


@sc("SC-040-18")
def test_the_dev_proxy_on_another_loopback_port_may_write(client):
    """`make web` serves the page on :5173 and forwards /api to :8000: both are this computer."""
    local = TestClient(client.app, base_url="http://127.0.0.1:8000", headers={"X-Lastseen": "1"})
    r = local.post("/api/routines/gym/run", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 201
    r = local.post("/api/routines/gym/run", headers={"Origin": "http://evil.example:8000"})
    assert r.status_code == 403


@sc("SC-040-19")
def test_only_this_computers_own_names_are_answered(client, tmp_path):
    for host in ("attacker.example", "attacker.example:8000", "127.0.0.1.attacker.example", "localhost.evil:80"):
        r = client.get("/api/summary", headers={"Host": host})
        assert (r.status_code, r.json()["error"]) == (400, "bad_host"), host
        assert "LASTSEEN_ALLOWED_HOSTS" in r.json()["detail"]
    for host in ("127.0.0.1:8000", "localhost:5173", "[::1]:8000", "LOCALHOST", "127.0.0.1"):
        assert client.get("/api/summary", headers={"Host": host}).status_code == 200, host
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>lastseen</title>")
    page = TestClient(create_app(tmp_path / "d", web_dist=dist))
    assert page.get("/", headers={"Host": "attacker.example"}).status_code == 400
    assert page.get("/", headers={"Host": "localhost:8000"}).status_code == 200


@sc("SC-040-19")
def test_the_allowed_hosts_setting_adds_names(tmp_path, monkeypatch):
    monkeypatch.setenv("LASTSEEN_ALLOWED_HOSTS", " mac.tail1234.ts.net , *.home.example")
    c = TestClient(create_app(tmp_path / "d", web_dist=tmp_path / "no-dist"))
    ok = ("mac.tail1234.ts.net", "MAC.tail1234.ts.net:443", "nas.home.example", "a.b.home.example:8000", "localhost")
    for host in ok:
        assert c.get("/api/health", headers={"Host": host}).status_code == 200, host
    for host in ("other.tail1234.ts.net", "home.example", "home.example.evil.example", "testserver"):
        assert c.get("/api/health", headers={"Host": host}).status_code == 400, host
    given = TestClient(create_app(tmp_path / "e", web_dist=tmp_path / "no-dist", allowed_hosts=["NAS.Home.Example."]))
    assert given.get("/api/health", headers={"Host": "nas.home.example:8000"}).status_code == 200
    assert given.get("/api/health", headers={"Host": "mac.tail1234.ts.net"}).status_code == 400   # replaces the env


@sc("SC-040-19")
def test_a_request_without_a_host_is_refused():
    import asyncio
    from lastseen.guard import LocalOnly

    async def app(scope, receive, send):                 # never reached
        raise AssertionError("the guard let it through")

    sent = []

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request", "body": b""}

    guard = LocalOnly(app, ())
    scope = {"type": "http", "method": "GET", "path": "/api/summary", "headers": []}
    asyncio.run(guard(scope, receive, send))
    assert sent[0]["status"] == 400
    assert json.loads(sent[1]["body"])["error"] == "bad_host"


# ── B-13 ────────────────────────────────────────────────────────────────────
@sc("SC-040-20")
def test_moving_more_than_200_things_at_once_is_refused(client):
    world = client.app.state.world
    before = head(world)
    many = [f"thing-{i}" for i in range(201)]
    r = client.post("/api/sightings/bulk", json={"items": many, "location": "room-1"})
    assert (r.status_code, r.json()["error"]) == (422, "validation_error")
    with pytest.raises(DomainError) as err:
        world.record_bulk({"items": many, "location": "room-1"})
    assert (err.value.code, err.value.detail) == ("validation_error", "Move at most 200 things at once.")
    assert head(world) == before
    r = client.post("/api/sightings/bulk", json={"items": many[:200], "location": "room-1"})
    assert r.json()["error"] == "not_found"                                    # 200 passes the limit
    two = [i["id"] for i in client.get("/api/items").json()[:2]]
    assert client.post("/api/sightings/bulk", json={"items": two, "location": "room-1"}).status_code == 201


# ── B-14 ────────────────────────────────────────────────────────────────────
@sc("SC-040-21")
def test_duplicates_are_the_same_as_the_pairwise_loop():
    import random
    from rapidfuzz import fuzz
    from lastseen.search import near_duplicates
    rng = random.Random(40)
    words = ["blue", "wool", "scarf", "black", "leather", "wallet", "usb", "c", "charger", "red", "pen",
             "phone", "case", "steel", "water", "bottle", "house", "keys", "spare", "glasses"]
    names = []
    for _ in range(2000):
        name = " ".join(rng.sample(words, rng.randint(2, 4)))
        if rng.random() < 0.1:
            name = name[:-1] if len(name) > 5 else name + "s"                 # a typo
        names.append(name.title() if rng.random() < 0.5 else name)
    low = [n.lower() for n in names]
    old = []
    for a in range(len(low)):
        for b in range(a + 1, len(low)):
            s = fuzz.token_sort_ratio(low[a], low[b])
            if s >= 90:
                old.append((a, b, s))
    assert len(old) > 100
    assert near_duplicates(names) == old


@sc("SC-040-21")
def test_organise_suggestions_and_duplicates_are_unchanged(sample):
    from rapidfuzz import fuzz
    sample.create_item({"name": "Blue umbrella"})
    sample.create_item({"name": "Umbrella blue"})
    sample.create_item({"name": "Wireless mouse"})
    out = sample.organise()
    assert out["uncategorised"]
    for row in out["uncategorised"]:
        i = row["item"]
        assert row["suggestions"] == sample.suggest_category(i["name"], i.get("brand") or "", i.get("tags"))
    items = sample.store.items()
    old = [(items[a]["id"], items[b]["id"], s) for a in range(len(items)) for b in range(a + 1, len(items))
           if (s := fuzz.token_sort_ratio(items[a]["name"].lower(), items[b]["name"].lower())) >= 90]
    assert [(d["a"]["id"], d["b"]["id"], d["similarity"]) for d in out["duplicates"]] == old
    assert any({d["a"]["name"], d["b"]["name"]} == {"Blue umbrella", "Umbrella blue"} for d in out["duplicates"])


# ── B-15 ────────────────────────────────────────────────────────────────────
@sc("SC-040-22")
def test_probably_here_is_the_same_as_scoring_everything(sample):
    from lastseen.placeview import LIKELY_MIN
    nonempty = 0
    for lid, loc in sample.locations.items():
        if loc["kind"] == "home":
            continue
        inside = {lid, *sample._descendants_of(lid)}
        old = []
        for d in sample.store.items():
            if (d.get("last_seen") or {}).get("location") in inside:
                continue
            here = sum(x["p"] for x in sample.likely(d)["likely"] if x["location"] in inside)
            if here >= LIKELY_MIN:
                old.append(sample._lite(d) | {"p_here": round(here, 3), "last_seen": d.get("last_seen")})
        old.sort(key=lambda r: -r["p_here"])
        got = sample.place_view(lid)["probably"]
        assert got == old[:12], lid
        nonempty += bool(got)
    assert nonempty >= 3


# ── B-16 ────────────────────────────────────────────────────────────────────
@sc("SC-040-23")
def test_a_sighting_answers_its_blob_without_asking_git_again(world):
    ids = build_room(world)
    world.create_item({"name": "Wallet"})
    calls = []
    real = world.repo.rev_parse_many
    world.repo.rev_parse_many = lambda specs: calls.append(list(specs)) or real(specs)
    out = world.record_sighting({"item": "wallet", "location": ids["shelf"]})
    assert out["blob"] == git(world, "rev-parse", f"{out['commit']}:items/wallet.yaml").strip()
    assert len(calls) == 1
    older = world.record_sighting({"item": "wallet", "location": ids["ntop"],
                                   "seen_at": iso(now() - timedelta(days=1))})
    assert older["blob"] == git(world, "rev-parse", f"{older['commit']}:items/wallet.yaml").strip()
    assert older["blob"] == out["blob"] and len(calls) == 1                 # the file wasn't rewritten
    assert world.summary()["commits"] == count(world)


# ── B-17 ────────────────────────────────────────────────────────────────────
def overlap(a: dict, b: dict) -> float:
    ix = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    iy = min(a["y"] + a["d"], b["y"] + b["d"]) - max(a["y"], b["y"])
    return max(0.0, ix) * max(0.0, iy)


@sc("SC-040-24")
def test_suggested_rooms_never_sit_on_drawn_rooms(world):
    a = world.create_location({"name": "Room A", "kind": "room"})["id"]
    b = world.create_location({"name": "Room B", "kind": "room"})["id"]
    hall = world.create_location({"name": "Hall", "kind": "room"})["id"]
    world.save_plan({a: {"x": 0, "y": 0, "w": 7.8, "d": 5.6}, b: {"x": 8, "y": 0, "w": 7.6, "d": 3},
                     hall: {"x": 8, "y": 3.2, "w": 7.6, "d": 2.4}})               # x 0–15.6, y 0–5.6
    utility = world.create_location({"name": "Utility", "kind": "room"})["id"]
    rooms = {r["id"]: r for r in world.plan()["rooms"]}
    u = rooms[utility]["geometry"]
    assert rooms[utility]["proposed"] and u["x"] == 0 and u["y"] >= 5.6
    assert all(overlap(u, rooms[r]["geometry"]) == 0 for r in (a, b, hall))
    for i in range(8):
        world.create_location({"name": f"Spare {i}", "kind": "room"})
    boxes = [r["geometry"] for r in world.plan()["rooms"]]
    assert len(boxes) == 12
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            assert overlap(boxes[i], boxes[j]) == 0, (i, j)


@sc("SC-040-24")
def test_with_nothing_drawn_the_first_suggestion_is_at_the_origin(world):
    world.create_location({"name": "Study", "kind": "room"})
    g = world.plan()["rooms"][0]["geometry"]
    assert (g["x"], g["y"]) == (0, 0)


# ── B-18 ────────────────────────────────────────────────────────────────────
@sc("SC-040-25")
def test_overlapping_rooms_are_saved_with_a_warning(client):
    world = client.app.state.world
    utility = client.post("/api/locations", json={"name": "Utility", "kind": "room", "parent": "home"}).json()["id"]
    r = client.put("/api/plan", json={"places": {utility: {"x": 6, "y": 4.5, "w": 3, "d": 2}}})
    assert r.status_code == 200 and r.json()["changed"] == 1
    assert r.json()["warnings"] == [{"place": utility, "overlaps": "hall", "area_m2": 2.86,
                                     "detail": "Utility overlaps Hall by 2.9 m²."}]
    assert world.locations[utility]["geometry"]["x"] == 6
    touching = client.put("/api/plan", json={"places": {utility: {"x": 4, "y": 5.6, "w": 2, "d": 2}}})
    assert touching.status_code == 200 and touching.json()["warnings"] == []
    sliver = client.put("/api/plan", json={"places": {utility: {"x": 4, "y": 5.55, "w": 2, "d": 2}}})
    assert sliver.json()["warnings"] == []                                     # a shared 5 cm wall is fine
    client.put("/api/plan", json={"places": {utility: {"x": 6, "y": 4.5, "w": 3, "d": 2}}})
    kitchen = world.locations["kitchen"]["geometry"]
    other = client.put("/api/plan", json={"places": {"kitchen": kitchen | {"h": 2.6}}})
    assert other.status_code == 200 and other.json()["warnings"] == []        # Utility/Hall weren't sent


# ── B-19 ────────────────────────────────────────────────────────────────────
@sc("SC-040-26")
def test_furniture_in_a_suggested_room_saves_with_its_room(empty_client):
    c = empty_client
    world = c.app.state.world
    study = c.post("/api/locations", json={"name": "Study", "kind": "room", "parent": "home"}).json()["id"]
    desk = c.post("/api/locations", json={"name": "Desk", "kind": "zone", "parent": study}).json()["id"]
    room = next(r for r in c.get("/api/plan").json()["rooms"] if r["id"] == study)
    assert room["proposed"]
    g = room["geometry"]
    zone = {"x": g["x"] + 0.2, "y": g["y"] + 0.2, "w": 1.2, "d": 0.6, "h": 0.75, "z": 0}
    before = head(world)
    alone = c.put("/api/plan", json={"places": {desk: zone}})
    assert (alone.status_code, alone.json()["error"], alone.json()["place"]) == (422, "parent_not_on_plan", desk)
    assert head(world) == before
    both = c.put("/api/plan", json={"places": {desk: zone, study: g}})
    assert both.status_code == 200 and both.json()["changed"] == 2
    assert count(world) == int(git(world, "rev-list", "--count", before)) + 1
    assert world.locations[study]["geometry"] == g and world.locations[desk]["geometry"]["w"] == 1.2
