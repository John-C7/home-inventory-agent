"""Spec 035: add many things at once (typed lists and CSV files), one commit, Undo, and the CSV export."""
import csv
import io

import pytest

from lastseen.bulk import csv_cell, parse_typed, read_csv
from lastseen.service import World

from .conftest import app_client, git

sc = pytest.mark.scenario
SHELF = "garage-shelf-2"
TEXT = "drill, spirit level, allen keys, two extension leads"


def garage(w: World) -> dict:
    g = w.create_location({"name": "Garage", "kind": "room", "parent": "home"})["id"]
    s2 = w.create_location({"name": "Shelf 2", "kind": "zone", "parent": g})["id"]
    s1 = w.create_location({"name": "Shelf 1", "kind": "zone", "parent": g})["id"]
    assert s2 == SHELF
    return {"garage": g, "shelf2": s2, "shelf1": s1}


def world_of(client) -> World:
    return client.app.state.world


def n_commits(w: World) -> int:
    return int(git(w, "rev-list", "--count", "HEAD"))


def subject(w: World, rev: str = "HEAD") -> str:
    return git(w, "log", "-1", "--format=%s", rev).strip()


def body(w: World, rev: str = "HEAD") -> list[str]:
    return [l for l in git(w, "log", "-1", "--format=%b", rev).splitlines() if l.startswith("- ")]


def preview(client, **body) -> dict:
    r = client.post("/api/items/bulk/preview", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def apply(client, rows: list[dict], status: int = 201) -> dict:
    r = client.post("/api/items/bulk/apply", json={"rows": rows})
    assert r.status_code == status, r.text
    return r.json()


def to_csv(rows: list[list[str]], delimiter: str = ",") -> str:
    buf = io.StringIO()
    csv.writer(buf, delimiter=delimiter).writerows(rows)
    return buf.getvalue()


@pytest.fixture
def gclient(empty_client):
    garage(world_of(empty_client))
    return empty_client


@sc("SC-035-01")
def test_preview_writes_nothing(gclient):
    w = world_of(gclient)
    head = w.repo.head()
    out = preview(gclient, text=TEXT, location=SHELF)
    rows = out["rows"]
    assert [r["name"] for r in rows] == ["Drill", "Spirit level", "Allen keys", "Extension lead", "Extension lead 2"]
    assert all(r["location"] == SHELF for r in rows)
    assert all(r["category"] for r in rows)
    by = {r["name"]: r for r in rows}
    assert by["Drill"]["category"] == "tools" and by["Drill"]["category_suggested"] is True
    assert by["Allen keys"]["category"] == "tools"
    assert by["Extension lead"]["qty"] == 2 and by["Extension lead 2"]["qty"] == 2
    assert all(r["action"] == "new" and r["problem"] is None and r["duplicate_of"] is None for r in rows)
    assert w.repo.head() == head
    assert w.store.items() == []


@sc("SC-035-02")
def test_apply_is_one_commit(gclient):
    w = world_of(gclient)
    rows = preview(gclient, text=TEXT, location=SHELF)["rows"]
    before = n_commits(w)
    head = w.repo.head()
    out = apply(gclient, rows)
    assert n_commits(w) == before + 1
    assert git(w, "rev-parse", "HEAD^").strip() == head
    assert subject(w) == "item: add 5 items @ Garage / Shelf 2"
    assert git(w, "log", "-1", "--format=%(trailers:key=Kind,valueonly)").strip() == "catalogue"
    status = [l.split("\t") for l in git(w, "show", "--name-status", "--format=", "HEAD").splitlines() if l]
    added_items = [p for s, p in status if s == "A" and p.startswith("items/")]
    assert len(added_items) == 5
    patch = git(w, "show", "--format=", "HEAD", "--", "sightings")
    lines = [l for l in patch.splitlines() if l.startswith("+{")]
    assert len(lines) == 5 and all(f'"location": "{SHELF}"' in l for l in lines)
    assert len(body(w)) == 5 and "- Drill: never seen → Garage / Shelf 2" in body(w)
    assert out["added"] == 5 and out["merged"] == 0 and out["commit"] == w.repo.head()
    assert out["place"]["id"] == SHELF and out["done"].startswith("Added 5 things")
    names = sorted(i["name"] for i in w.store.items())
    assert names == ["Allen keys", "Drill", "Extension lead", "Extension lead 2", "Spirit level"]
    assert all(i["last_seen"]["location"] == SHELF for i in w.store.items())
    assert w.sentence(w.store.commit(w.repo.head())) == "You added 5 things at Shelf 2, Garage"
    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-035-02")
def test_apply_subjects_and_unplaced_rows(gclient):
    w = world_of(gclient)
    apply(gclient, [{"line": 1, "name": "Torch", "action": "new"}, {"line": 2, "name": "Tape", "action": "new"}])
    assert subject(w) == "item: add 2 items"
    assert sorted(body(w)) == ["- Tape: added, not placed yet", "- Torch: added, not placed yet"]
    apply(gclient, [{"line": 1, "name": "Saw", "location": "garage-shelf-1", "action": "new"},
                    {"line": 2, "name": "Level", "location": SHELF, "action": "new"}])
    assert subject(w) == "item: add 2 items (several places)"
    assert w.sentence(w.store.commit(w.repo.head())) == "You added 2 things in several places"
    apply(gclient, [{"line": 1, "name": "Glue", "location": SHELF, "action": "new"}])
    assert subject(w) == "item: add Glue @ Garage / Shelf 2"
    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-035-03")
def test_duplicates_are_flagged(gclient):
    w = world_of(gclient)
    w.create_item({"name": "Spirit level", "tags": ["tools"]})
    n_items = len(w.store.items())
    row = preview(gclient, text="spirit level", location=SHELF)["rows"][0]
    assert row["duplicate_of"] == "spirit-level" and row["duplicate_name"] == "Spirit level"
    assert row["action"] == "merge"
    head = w.repo.head()
    out = apply(gclient, [row | {"tags": ["garage"], "aliases": ["level"]}])
    assert len(w.store.items()) == n_items
    level = w.store.item("spirit-level")
    assert level["tags"] == ["tools", "garage"] and level["aliases"] == ["level"]
    assert level["last_seen"]["location"] == SHELF
    assert out["merged"] == 1 and out["added"] == 0
    assert git(w, "rev-parse", "HEAD^").strip() == head
    # skip writes nothing for that row; a batch of only skips is refused
    head = w.repo.head()
    out = apply(gclient, [row | {"action": "skip"}, {"line": 2, "name": "Drill", "action": "new"}])
    assert out["added"] == 1 and out["skipped"] == 1
    assert "spirit-level" not in git(w, "show", "--name-only", "--format=", "HEAD")
    head = w.repo.head()
    err = apply(gclient, [row | {"action": "skip"}], status=422)
    assert err["error"] == "validation_error" and w.repo.head() == head


@sc("SC-035-03")
def test_merge_needs_a_live_thing(gclient):
    w = world_of(gclient)
    head = w.repo.head()
    err = apply(gclient, [{"line": 3, "name": "Spirit level", "action": "merge", "duplicate_of": "nope"}], status=422)
    assert err["detail"].startswith("Row 3:") and w.repo.head() == head


@sc("SC-035-04")
def test_a_bad_row_rejects_the_batch(gclient):
    w = world_of(gclient)
    data = [["name", "category", "location", "price", "currency"]]
    data += [[f"Thing {n}", "tools", "Garage / Shelf 2", "12.50", "EUR"] for n in range(5)]
    data += [["Broken one", "tools", "Garage / Shelf 2", "abc", "EUR"]]          # row 7 (the header is row 1)
    out = preview(gclient, csv=to_csv(data))
    rows = out["rows"]
    assert out["source"] == "csv" and [r["line"] for r in rows] == [2, 3, 4, 5, 6, 7]
    assert rows[0]["price"] == 12.5 and rows[0]["location"] == SHELF and rows[0]["category_suggested"] is False
    assert rows[5]["problem"] and "price" in rows[5]["problem"]
    head = w.repo.head()
    err = apply(gclient, rows, status=422)
    assert err["error"] == "validation_error"
    assert err["detail"].startswith("Row 7:")
    assert [r["line"] for r in err["rows"]] == [7] and "price" in err["rows"][0]["problem"]
    assert w.repo.head() == head and w.store.items() == []


@sc("SC-035-04")
def test_every_problem_is_listed(gclient):
    w = world_of(gclient)
    head = w.repo.head()
    rows = [{"line": 2, "name": "", "action": "new"},
            {"line": 3, "name": "Ok", "location": "home", "action": "new"},
            {"line": 4, "name": "Ok 2", "category": "nope", "action": "new"},
            {"line": 5, "name": "Ok 3", "purchase_date": "3rd May", "action": "new"},
            {"line": 6, "name": "Fine", "action": "new"}]
    err = apply(gclient, rows, status=422)
    assert [r["line"] for r in err["rows"]] == [2, 3, 4, 5]
    assert err["detail"].startswith("Row 2:") and "3 more" in err["detail"]
    assert w.repo.head() == head


@sc("SC-035-04")
def test_rows_that_arent_rows_are_problems_not_crashes(gclient):
    w = world_of(gclient)
    head = w.repo.head()
    with pytest.raises(Exception) as exc:
        w.bulk_apply({"rows": ["x", {"line": 2, "name": "Ok", "location": ["x"], "action": "new"},
                                {"line": 3, "name": "Priced", "price": True, "action": "new"}]})
    err = exc.value
    assert getattr(err, "status", None) == 422 and err.detail.startswith("Row 1:")
    assert [r["line"] for r in err.extra["rows"]] == [1, 2, 3]
    assert w.repo.head() == head


@sc("SC-035-05")
def test_homebox_headers(gclient):
    data = [["HB.import_ref", "Name", "Location", "Labels", "Purchase Price", "Manufacturer", "Quantity", "Serial Number"],
            ["1", "Cordless drill", "Garage / Shelf 2", "power; diy", "89.99", "Makita", "1", "X1"],
            ["2", "Clamp", "Shelf 2", "", "", "", "2", ""]]
    out = preview(gclient, csv=to_csv(data))
    rows = out["rows"]
    assert [r["name"] for r in rows] == ["Cordless drill", "Clamp", "Clamp 2"]
    drill = rows[0]
    assert drill["location"] == SHELF and drill["tags"] == ["power", "diy"] and drill["price"] == 89.99
    assert drill["brand"] == "Makita"
    assert rows[1]["location"] == SHELF and rows[1]["qty"] == 2 and rows[2]["line"] == 3
    assert any("Serial Number" in x and "import_ref" in x for x in out["warnings"])


@sc("SC-035-05")
def test_csv_separators_and_unknown_places(gclient):
    w = world_of(gclient)
    w.create_location({"name": "Shelf 2", "kind": "zone", "parent": w.create_location(
        {"name": "Study", "kind": "room", "parent": "home"})["id"]})
    data = [["Name", "Location", "Category"], ["Pliers", "Shelf 2", "Tools"], ["Hat", "The moon", "Clothing › Hats, scarves & gloves"]]
    rows = preview(gclient, csv=to_csv(data, ";"))["rows"]
    assert rows[0]["location"] is None and "could be" in (rows[0]["note"] or "")     # two "Shelf 2"s: not a guess
    assert rows[0]["category"] == "tools"
    assert rows[1]["location"] is None and "The moon" in rows[1]["note"]
    assert rows[1]["category"] == "hats-scarves" and rows[1]["category_suggested"] is False
    # a place it can't match is a note, not a problem: the row is added without a place
    assert all(r["problem"] is None for r in rows)
    assert apply(gclient, rows)["added"] == 2


@sc("SC-035-06")
def test_csv_round_trip(sample, tmp_path):
    csv_text = sample.export_csv()
    target = World(tmp_path / "target")

    def copy(nodes, parent):
        for n in nodes:
            if n["id"] in ("home", "elsewhere"):
                copy(n["children"], n["id"])
                continue
            made = target.create_location({"name": n["name"], "kind": n["kind"], "parent": parent,
                                           "phrase": n.get("phrase")})
            assert made["id"] == n["id"]
            copy(n["children"], made["id"])
    copy(sample.location_tree(), None)
    out = target.bulk_preview({"csv": csv_text})
    assert not [r for r in out["rows"] if r["problem"]]
    target.bulk_apply({"rows": out["rows"]})

    def facts(w):
        return {(i["name"], tuple(i["category_path"]), w.short_path(i["last_seen"]["location"]) if i["last_seen"] else None,
                 i["last_seen"]["at"] if i["last_seen"] else None) for i in w.list_items()}
    assert facts(target) == facts(sample)
    assert len(target.list_items()) == len(sample.list_items())


@sc("SC-035-11")
def test_undo_a_bulk_add(gclient):
    w = world_of(gclient)
    w.create_item({"name": "Spirit level"})
    rows = [{"line": 1, "name": "Drill", "location": SHELF, "action": "new"},
            {"line": 2, "name": "Saw", "location": SHELF, "action": "new"},
            {"line": 3, "name": "Tape", "action": "new"},
            {"line": 4, "name": "spirit level", "aliases": ["level"], "action": "merge", "duplicate_of": "spirit-level"}]
    out = apply(gclient, rows)
    w.update_item("spirit-level", {"tags": ["kept"]})              # an edit since: stays
    r = gclient.post(f"/api/commits/{out['commit']}/undo")
    assert r.status_code == 201, r.text
    undo = r.json()
    assert subject(w) == "undo item: add 3 items @ Garage / Shelf 2"
    for iid in ("drill", "saw", "tape"):
        assert w.store.item(iid)["archived"] is True
    level = w.store.item("spirit-level")
    assert level["aliases"] == [] and level["tags"] == ["kept"] and not level["archived"]
    assert w.store.sightings_for("drill") == [] and w.store.sightings_for("saw") == []   # retracted
    assert undo["done"].startswith("Undone:") and "archived" in undo["done"]
    row = gclient.get(f"/api/commits/{w.repo.head()}").json()
    assert row["sentence"].startswith("You undid: added")
    hist = {c["sha"]: c for c in gclient.get("/api/commits?limit=10").json()["commits"]}
    assert hist[out["commit"]]["undoable"] is False and hist[out["commit"]]["undone_by"] == w.repo.head()
    again = gclient.post(f"/api/commits/{out['commit']}/undo")
    assert again.status_code == 409 and again.json()["error"] == "already_undone"
    snap = w.store.snapshot()
    w.rebuild()
    assert w.store.snapshot() == snap


@sc("SC-035-11")
def test_undo_a_single_add(gclient):
    w = world_of(gclient)
    r = gclient.post("/api/items", json={"name": "Hammer"})
    sha = r.json()["commit"]
    hist = {c["sha"]: c for c in gclient.get("/api/commits?limit=5").json()["commits"]}
    assert hist[sha]["undoable"] is True
    assert gclient.post(f"/api/commits/{sha}/undo").status_code == 201
    assert w.store.item("hammer")["archived"] is True
    assert subject(w) == "undo item: add Hammer"
    edit = w.update_item("hammer", {"notes": "x"})["commit"]
    hist = {c["sha"]: c for c in gclient.get("/api/commits?limit=5").json()["commits"]}
    assert hist[edit]["undoable"] is False                      # edits are still undone by editing back


@sc("SC-035-12")
def test_typed_lists_in_your_words():
    rows = parse_typed("2x HDMI cables, 3 batteries, three torches, a tape measure, my drill\nboxes x2")
    names = [(r["name"], r["qty"]) for r in rows]
    assert names == [("HDMI cable", 2), ("HDMI cable 2", 2), ("Battery", 3), ("Battery 2", 3), ("Battery 3", 3),
                     ("Torch", 3), ("Torch 2", 3), ("Torch 3", 3), ("Tape measure", 1), ("Drill", 1),
                     ("Box", 2), ("Box 2", 2)]
    assert [r["line"] for r in rows][:3] == [1, 1, 2]
    assert [r["name"] for r in parse_typed("allen keys; glasses + a couple of bags")] == ["Allen keys", "Glasses", "Bag", "Bag 2"]
    assert parse_typed("  ,, and ") == []
    # a size isn't a count, and a pair of something is one thing
    assert [r["name"] for r in parse_typed("12 inch ruler, 2x4 timber, 5 litre watering can, 4 way extension lead")] == \
        ["12 inch ruler", "2x4 timber", "5 litre watering can", "4 way extension lead"]
    assert [r["name"] for r in parse_typed("a pair of scissors, two pairs of socks")] == ["Scissors", "Socks", "Socks 2"]
    # a count over 50 makes 50 and says so on the first row
    big = parse_typed("100 envelopes")
    assert len(big) == 50 and "50" in big[0]["qty_note"]


@sc("SC-035-12")
def test_a_place_at_the_end(gclient):
    out = preview(gclient, text="drill and spirit level on shelf 2")
    assert [r["name"] for r in out["rows"]] == ["Drill", "Spirit level"]
    assert all(r["location"] == SHELF for r in out["rows"])
    long = preview(gclient, text="x" * 81)["rows"][0]
    assert long["problem"] and "80" in long["problem"]


@sc("SC-035-13")
def test_export_is_a_pure_read(client):
    w = world_of(client)
    w.create_item({"name": "=SUM(A1)"})
    head = w.repo.head()
    r = client.get("/api/export/items.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'attachment; filename="lastseen-items-' in r.headers["content-disposition"]
    assert w.repo.head() == head
    assert r.text.startswith("\ufeff")                      # so Excel reads it as UTF-8
    rows = list(csv.reader(io.StringIO(r.text.lstrip("\ufeff"))))
    assert rows[0] == ["id", "name", "brand", "model", "category_path", "home", "last_seen_place", "last_seen_at",
                       "likely_place", "likely_p", "price", "currency", "purchase_date", "tags", "commit"]
    live = w.list_items()
    assert len(rows) - 1 == len(live)
    by = {row[0]: dict(zip(rows[0], row)) for row in rows[1:]}
    assert by["sum-a1"]["name"] == "'=SUM(A1)"
    keys = by["house-keys"]
    assert keys["commit"] == w.store.item("house-keys")["_version"]["commit"][:7]
    assert keys["last_seen_place"] == w.short_path(w.store.item("house-keys")["last_seen"]["location"])
    assert keys["category_path"] == "Keys & access"
    assert 0 < float(keys["likely_p"]) <= 1
    assert read_csv(r.text)["rows"][-1]["name"] in {i["name"] for i in live}
    names = {x["name"] for x in read_csv(r.text)["rows"]}
    assert "=SUM(A1)" in names
    assert csv_cell("-5") == "'-5" and csv_cell("Drill") == "Drill" and csv_cell(None) == ""


@sc("SC-035-14")
def test_at_most_200_at_once(gclient):
    w = world_of(gclient)
    out = preview(gclient, text=", ".join(f"thing {n}" for n in range(201)))
    assert len(out["rows"]) == 200 and out["total"] == 201
    assert any("200" in x for x in out["warnings"])
    head = w.repo.head()
    rows = [{"line": n, "name": f"Thing {n}", "action": "new"} for n in range(201)]
    r = gclient.post("/api/items/bulk/apply", json={"rows": rows})
    assert r.status_code == 422 and w.repo.head() == head
    with pytest.raises(Exception) as exc:
        w.bulk_apply({"rows": rows})
    assert "200" in str(getattr(exc.value, "detail", exc.value))
    assert w.repo.head() == head


def test_preview_needs_something(gclient):
    r = gclient.post("/api/items/bulk/preview", json={"text": "  "})
    assert r.status_code == 422 and r.json()["error"] == "validation_error"
    r = gclient.post("/api/items/bulk/preview", json={"text": "drill", "location": "nope"})
    assert r.status_code == 404
    r = gclient.post("/api/items/bulk/preview", json={"csv": "name,location\n\n"})
    assert r.status_code == 422 and "no things" in r.json()["detail"]


def test_writes_need_the_header(tmp_path):
    from fastapi.testclient import TestClient

    from lastseen.api import create_app
    app = create_app(tmp_path / "d", web_dist=tmp_path / "no-dist")
    bare = TestClient(app, base_url="http://127.0.0.1")
    assert bare.post("/api/items/bulk/apply", json={"rows": [{"line": 1, "name": "x", "action": "new"}]}).status_code == 403
    assert app_client(app).get("/api/export/items.csv").status_code == 200
