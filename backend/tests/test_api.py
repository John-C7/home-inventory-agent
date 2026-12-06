"""HTTP contract: status codes, error shapes, and the dashboard read models (specs 001–006)."""
import pytest

sc = pytest.mark.scenario


def test_search_endpoint_answers(client):
    body = client.get("/api/search", params={"q": "Steve madden watch"}).json()
    top = body["results"][0]
    assert body["tokens"] == ["steve", "madden", "watch"]
    assert top["location"]["phrase"] == "Top shelf of the desk, Room 1"
    assert len(top["version"]["commit"]) == 40 and len(top["version"]["blob"]) == 40


def test_errors_have_one_shape(client):
    missing = client.get("/api/items/nope")
    assert missing.status_code == 404
    assert set(missing.json()) >= {"error", "detail"}
    invalid = client.post("/api/items", json={"brand": "no name"})
    assert (invalid.status_code, invalid.json()["error"]) == (422, "validation_error")
    assert invalid.json()["fields"][0]["field"] == "name"


def test_create_item_then_log_a_sighting_over_http(client):
    created = client.post("/api/items", json={"name": "Kindle Paperwhite"})
    assert created.status_code == 201
    assert created.json()["category"] == "computing"
    seen = client.post("/api/sightings", json={"item": "kindle-paperwhite", "location": "room-1-nightstand-top"})
    assert seen.status_code == 201
    versions = client.get("/api/items/kindle-paperwhite/versions").json()
    assert [v["change"] for v in versions] == ["moved", "created"]
    diff = client.get(f"/api/versions/{versions[0]['commit']}/diff",
                      params={"path": "items/kindle-paperwhite.yaml"}).json()["diff"]
    assert "+  location: room-1-nightstand-top" in diff


def test_diff_rejects_unsafe_input(client):
    assert client.get("/api/versions/--output=x/diff", params={"path": "items/a.yaml"}).status_code == 404
    assert client.get("/api/versions/abcdef1/diff", params={"path": "../etc/passwd"}).status_code == 404


def test_sighting_at_home_is_too_vague(client):
    r = client.post("/api/sightings", json={"item": "wallet", "location": "home"})
    assert (r.status_code, r.json()["error"]) == (422, "too_vague")


@sc("SC-006-03")
def test_summary_matches_items(client):
    s = client.get("/api/summary").json()
    items = client.get("/api/items").json()
    assert s["items"] == len(items) == 33      # 18 things + 15 garments (iteration 3: tennis racket, balls)
    assert s["never_placed"] == sum(1 for i in items if not i["last_seen"])
    assert s["stale"] >= 2  # passport (21 d) and screwdriver set (16 d)
    assert any(a["id"] == "passport" for a in s["attention"])
    assert len(s["recent"]) == 8


@sc("SC-006-07")
def test_organise_queues(client):
    o = client.get("/api/organise").json()
    assert [i["id"] for i in o["never_placed"]] == ["gym-card"]
    assert o["stale"][0]["id"] == "passport"  # critical first
    assert [u["item"]["id"] for u in o["uncategorised"]] == ["umbrella"]


@sc("SC-006-08")
def test_seed_only_into_an_empty_world(client, empty_client):
    assert client.post("/api/admin/seed").json()["error"] == "not_empty"
    assert empty_client.get("/api/summary").json()["items"] == 0


def test_rebuild_endpoint(client):
    out = client.post("/api/admin/rebuild").json()
    assert out["items"] == 33 and len(out["head"]) == 40


@sc("SC-006-01")
def test_concurrent_reads_do_not_interfere(client):
    """A page load fires many requests at once; each thread gets its own SQLite connection."""
    from concurrent.futures import ThreadPoolExecutor
    paths = ["/api/items", "/api/summary", "/api/today", "/api/plan", "/api/wardrobe", "/api/lists",
             "/api/organise", "/api/categories", "/api/locations"] * 4
    with ThreadPoolExecutor(max_workers=12) as pool:
        codes = list(pool.map(lambda p: client.get(p).status_code, paths))
    assert codes == [200] * len(paths)


def test_the_dashboard_page_is_never_cached(tmp_path, sample_template):
    import shutil
    from fastapi.testclient import TestClient
    from lastseen.api import create_app
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>lastseen</title>")
    (dist / "assets" / "index-abc123.js").write_text("console.log(1)")
    shutil.copytree(sample_template, tmp_path / "d")
    c = TestClient(create_app(tmp_path / "d", web_dist=dist))                   # reads need no header
    assert c.get("/").headers["cache-control"] == "no-cache"
    assert "immutable" in c.get("/assets/index-abc123.js").headers["cache-control"]
