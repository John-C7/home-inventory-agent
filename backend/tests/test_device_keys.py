"""Spec 059: a change is signed by the key it came with, and the computer's own controls stay on the computer."""
import json

import pytest
from fastapi.testclient import TestClient

from lastseen import cli, sync
from lastseen.api import create_app
from lastseen.devices import COOKIE, _hash
from lastseen.guard import COMPUTER_WRITES

sc = pytest.mark.scenario
H = {"X-Lastseen": "1"}
PHONE = "https://pc.tail1.ts.net"


@pytest.fixture
def app(tmp_path):
    app = create_app(tmp_path / "data", web_dist=tmp_path / "none", allowed_hosts=["*.ts.net"], api_token="agent-token")
    yield app
    app.state.world.store.close()


@pytest.fixture
def computer(app):
    return TestClient(app, base_url="http://127.0.0.1:8000", headers=H)


def pair(app_, computer, name, **more):
    phone = TestClient(app_, base_url=PHONE, headers=H)
    code = computer.post("/api/devices/code").json()["code"]
    r = phone.post("/api/devices/pair", json={"code": code, "name": name, **more})
    assert r.status_code == 201
    return phone, r


def by(app, client, thing, **headers) -> str | None:
    r = client.post("/api/categories", json={"name": thing}, headers=headers)
    assert r.status_code == 201, r.text
    return app.state.world.store.commit(r.json()["commit"])["by"]


@sc("SC-059-01")
def test_the_key_says_who_did_it(app, computer):
    one, _ = pair(app, computer, "John's Pixel")
    two, _ = pair(app, computer, "Sam")
    assert by(app, one, "A") == "John's Pixel"
    assert by(app, two, "B", **{"X-Lastseen-Actor": "John's Pixel"}) == "Sam"
    assert by(app, two, "C", **{"Tailscale-User-Name": "John", "Tailscale-User-Login": "john@example.com"}) == "Sam"
    assert by(app, computer, "D", **{"X-Lastseen-Actor": "Priya"}) == "Priya" and by(app, computer, "E") is None
    assert "By: John's Pixel" in app.state.world.repo.git("log", "--format=%B")
    assert [c["subject"] for c in computer.get("/api/commits", params={"by": "John's Pixel"}).json()["commits"]] == ["category: add A"]


@sc("SC-059-02")
def test_names_tell_phones_apart(app, computer):
    _, a = pair(app, computer, "Pixel")
    phone, b = pair(app, computer, "  pixel\n📱 ")
    assert (a.json()["name"], b.json()["name"]) == ("Pixel", "pixel 2")
    assert pair(app, computer, "📱")[1].json()["name"] == "Phone"
    renamed = computer.patch(f"/api/devices/{b.json()['id']}", json={"name": "Sam: By: root"})
    assert renamed.json()["name"] == "Sam By root" and by(app, phone, "A") == "Sam By root"
    assert computer.patch(f"/api/devices/{b.json()['id']}", json={"name": "PIXEL"}).json()["name"] == "PIXEL 2"
    assert computer.patch(f"/api/devices/{b.json()['id']}", json={"name": "Pixel 2"}).json()["name"] == "Pixel 2"      # its own
    assert computer.patch("/api/devices/nope", json={"name": "X"}).status_code == 404
    assert phone.patch(f"/api/devices/{b.json()['id']}", json={"name": "Boss"}).json()["error"] == "computer_only"
    long = pair(app, computer, "x" * 80)[1].json()["name"]
    assert len(long) == 40


@sc("SC-059-03")
def test_the_app_keeps_its_own_key(app, computer):
    phone, r = pair(app, computer, "Pixel app", app=True)
    key = r.json()["key"]
    assert "set-cookie" not in r.headers and r.headers["cache-control"] == "no-store" and COOKIE not in phone.cookies
    assert phone.get("/api/items").status_code == 401
    phone.headers["Authorization"] = f"Bearer {key}"
    assert phone.get("/api/items").status_code == 200 and by(app, phone, "A") == "Pixel app"
    bare = TestClient(app, base_url=PHONE, headers={"Authorization": f"Bearer {key}"})
    assert bare.post("/api/categories", json={"name": "B"}).json()["error"] == "forbidden_origin"
    code = computer.post("/api/devices/code").json()["code"]
    fresh = phone.post("/api/devices/pair", json={"code": code, "name": "Pixel app", "app": True}).json()
    assert fresh["name"] == "Pixel app" and len(computer.get("/api/devices").json()["devices"]) == 1
    assert phone.get("/api/items").status_code == 401                       # the old key went
    phone.headers["Authorization"] = f"bearer {fresh['key']}"
    assert phone.get("/api/items").status_code == 200
    assert key not in computer.get("/api/devices").text
    computer.delete(f"/api/devices/{fresh['id']}")
    assert phone.get("/api/items").json()["error"] == "not_paired"
    for odd in ("Bearer", "Bearer ", "Basic x", "Bearer é"):
        assert phone.get("/api/items", headers={"Authorization": odd.encode("latin-1")}).status_code == 401


@sc("SC-059-04")
def test_the_token_cant_reach_the_computers_controls(app, computer):
    agent = TestClient(app, base_url=PHONE, headers={"Authorization": "Bearer agent-token"})
    assert agent.get("/api/items").status_code == 200 and by(app, agent, "A") == "API token"
    writes = {(m, r.path) for r in app.routes if getattr(r, "path", "").startswith(COMPUTER_WRITES) for m in r.methods - {"GET", "HEAD"}}
    assert len(writes) > 12
    for method, path in writes:
        assert agent.request(method, path, json={}).json()["error"] == "computer_only", path
        local = {"Authorization": "Bearer agent-token", "X-Forwarded-For": "100.1.1.1"}
        assert TestClient(app, base_url="http://127.0.0.1").request(method, path, json={}, headers=local).json()["error"] == "computer_only"


@sc("SC-059-05")
def test_a_sign_in_in_the_backup_address_stays_here(app, computer, capsys):
    world = app.state.world
    url = "https://me:SECRET@127.0.0.1:1/home.git"
    put = lambda u: computer.post("/api/storage/sync/configure", json={"remote_url": u})        # noqa: E731
    assert put(url).json()["remote_url"] == "https://•••@127.0.0.1:1/home.git"
    phone, _ = pair(app, computer, "Pixel")
    for r in (phone.get("/api/storage/sync"), computer.get("/api/storage/sync"), computer.post("/api/storage/sync/push"),
              computer.get("/api/storage/jobs")):
        assert "SECRET" not in r.text
    assert put("https://•••@127.0.0.1:1/home.git").status_code == 200
    assert sync.load_sync_config(world.data_dir)["remote_url"] == url and world.repo.git("remote", "get-url", "backup").strip() == url
    assert put("https://•••@elsewhere.example/home.git").status_code == 422
    cli.main(["--data", str(world.data_dir), "sync", "status"])
    assert "SECRET" not in capsys.readouterr().out
    assert sync.mask_sign_in("ssh://john@nas/home.git") == "ssh://john@nas/home.git"
    assert sync.mask_sign_in("ssh://john:pw@nas/x https://ghp_token@github.com/x") == "ssh://•••@nas/x https://•••@github.com/x"
    assert json.loads((world.data_dir / "config" / "sync.json").read_text(encoding="utf-8"))["remote_url"] == url


# ── what an independent review found (2026-12-29) ───────────────────────────
@sc("SC-059-05")
@pytest.mark.parametrize("url", ["https://me:SECRET@p@nas/x.git", "https://me:pa/SECRET@nas/x.git", "https://nas/x.git?private_token=SECRET",
                                 "https://SECRET@nas/x.git", "ssh://me:SECRET@nas/x.git"])
def test_no_part_of_a_sign_in_shows(url):
    assert "SECRET" not in sync.mask_sign_in(f"fatal: unable to access '{url}': it said no")
    assert "it said no" in sync.mask_sign_in(f"fatal: unable to access '{url}': it said no")


@sc("SC-059-05")
def test_ordinary_addresses_show():
    for url in ("https://nas/x.git", "ssh://me@nas:22/x.git", "me@nas:x.git", "/media/usb/x.git"):
        assert sync.mask_sign_in(url) == url


@sc("SC-059-02")
def test_phones_paired_before_names_were_tidied(tmp_path):
    """Spec 054 kept a name as it was typed."""
    data = tmp_path / "data"
    (data / "config").mkdir(parents=True)
    names, keys = ["John's 📱", "a/b, phone", "Pixel", "pixel", "", "API token"], [f"key-{n}" for n in range(6)]
    (data / "config" / "devices.json").write_text(json.dumps({"devices": [
        {"id": str(n), "name": name, "hash": _hash(key), "paired_at": "2026-12-27", "last_used": "2026-12-27"}
        for n, (name, key) in enumerate(zip(names, keys))]}))
    app = create_app(data, web_dist=tmp_path / "none", allowed_hosts=["*.ts.net"])
    signed = []
    for n, key in enumerate(keys):
        phone = TestClient(app, base_url=PHONE, headers=H | {"Authorization": f"Bearer {key}", "X-Lastseen-Actor": "Priya"})
        signed.append(by(app, phone, f"Thing {n}"))
    assert signed == ["John's", "a b phone", "Pixel", "pixel 2", "Phone", "API token 2"]
    app.state.world.store.close()


@sc("SC-059-04")
def test_what_belongs_to_the_computer(app):
    """Written out, so a new route that changes where data goes, or that git can't bring back, has to be thought about here."""
    changes = {(m, r.path) for r in app.routes for m in getattr(r, "methods", None) or () if m not in ("GET", "HEAD", "OPTIONS")}
    phone, _ = pair(app, TestClient(app, base_url="http://127.0.0.1:8000", headers=H), "Pixel")
    only_here = {p for m, p in changes if p != "/api/devices/pair"
                 and phone.request(m, p.replace("{", "").replace("}", "")).json().get("error") == "computer_only"}
    assert only_here == {
        "/api/admin/rebuild", "/api/admin/seed", "/api/backup", "/api/backup/check-key", "/api/backup/run", "/api/backup/test",
        "/api/devices/code", "/api/devices/{device_id}", "/api/items/{iid}/pictures/{sha}", "/api/labels/base", "/api/reminders/config", "/api/reminders/dispatch",
        "/api/setup/leave-sample", "/api/storage/archive", "/api/storage/blobs/prune", "/api/storage/cache/save", "/api/storage/cache/warm",
        "/api/storage/compact", "/api/storage/sync/configure", "/api/storage/sync/encrypted-bundle", "/api/storage/sync/push"}
    left = {p.split("/")[2] for _, p in changes if p not in only_here}
    assert left == {"agent", "categories", "checks", "closet", "collections", "containers", "context", "commits", "devices", "events", "integrations",
                    "items", "laundry", "lists", "loans", "locations", "lost", "outfits", "photos", "places", "plan", "put-back", "quick",
                    "products", "reminders", "routines", "setup", "sightings", "studio", "uses", "wardrobe"}
