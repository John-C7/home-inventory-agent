"""Spec 054: phones are let in by pairing, and only as far as a phone should go (ADR-0026)."""
import json
import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lastseen import backup
from lastseen.api import create_app
from lastseen.devices import CODE_SECONDS, COOKIE, MAX_TRIES, Devices
from lastseen.errors import DomainError

from .conftest import git

sc = pytest.mark.scenario
H = {"X-Lastseen": "1"}
PHONE = "https://mac.tail1.ts.net"
WEB = Path(__file__).resolve().parents[2] / "web"


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path / "data", web_dist=tmp_path / "no-dist", allowed_hosts=["*.ts.net"], api_token="agent-token")


@pytest.fixture
def computer(app):
    return TestClient(app, base_url="http://127.0.0.1:8000", headers=H)


def a_phone(app, base=PHONE):
    return TestClient(app, base_url=base, headers=H)


def pair(computer, phone, name="Pixel"):
    code = computer.post("/api/devices/code").json()["code"]
    return phone.post("/api/devices/pair", json={"code": code, "name": name})


@sc("SC-054-01")
def test_a_device_that_isnt_paired_gets_nothing(app, computer):
    phone = a_phone(app)
    routes = [r for r in app.routes if getattr(r, "path", "").startswith("/api/") and r.path not in ("/api/health", "/api/devices/pair")]
    assert len(routes) > 100
    for r in routes:
        for method in r.methods - {"HEAD"}:
            path = r.path.replace("{", "").replace("}", "")
            got = phone.request(method, path)
            assert (got.status_code, got.json()["error"]) == (401, "not_paired"), (method, path)
    assert phone.get("/api/health").json() == {"ok": True, "api": 1, "shape": 3}
    assert "data_dir" in computer.get("/api/health").json()


@sc("SC-054-01")
@pytest.mark.parametrize("header", ["X-Forwarded-For", "X-Forwarded-Host", "Forwarded", "Tailscale-User-Login", "X-Real-IP"])
def test_a_forwarded_request_isnt_this_computer_whatever_name_it_claims(computer, header):
    assert computer.get("/api/items").status_code == 200
    r = computer.get("/api/items", headers={header: "100.64.0.9"})
    assert (r.status_code, r.json()["error"]) == (401, "not_paired")
    assert computer.post("/api/devices/code", headers={header: "100.64.0.9"}).status_code == 401


@sc("SC-054-02")
def test_a_code_pairs_one_phone_once(app, computer):
    phone, other = a_phone(app), a_phone(app)
    code = computer.post("/api/devices/code").json()["code"]
    r = phone.post("/api/devices/pair", json={"code": code.lower().replace("-", " "), "name": "  John's\n Pixel "})
    assert r.status_code == 201 and r.json()["name"] == "John's Pixel"
    cookie = r.headers["set-cookie"]
    for word in ("HttpOnly", "SameSite=strict", "Secure", "Path=/", "Max-Age=34560000"):
        assert word in cookie
    assert phone.cookies[COOKIE] not in r.text
    assert phone.get("/api/items").status_code == 200
    assert phone.post("/api/items", json={"name": "Umbrella"}).status_code == 201
    again = other.post("/api/devices/pair", json={"code": code, "name": "Other"})
    assert (again.status_code, again.json()["error"]) == (403, "bad_code")
    assert other.get("/api/items").status_code == 401
    plain = a_phone(app, "http://mac.tail1.ts.net")
    assert "Secure" not in pair(computer, plain).headers["set-cookie"]


@sc("SC-054-03")
def test_a_code_cant_be_guessed_or_kept(tmp_path):
    at = [0.0]
    d = Devices(tmp_path, clock=lambda: at[0])

    def refused(code):
        with pytest.raises(DomainError) as e:
            d.pair(code, "x")
        assert e.value.code == "bad_code"

    refused("AAAA-AAAA")                                   # no code is showing
    code = d.new_code()
    at[0] = CODE_SECONDS + 1
    refused(code)
    code = d.new_code()
    for _ in range(MAX_TRIES):
        refused("2222-2222")
    refused(code)
    old, new = d.new_code(), d.new_code()
    refused(old)
    refused("é")                                           # not ASCII, still an answer and not a crash
    d.pair(new, "x")
    assert len(d.list()) == 1


@sc("SC-054-04")
def test_removing_a_phone_works_at_once(app, computer):
    one, two = a_phone(app), a_phone(app)
    first = pair(computer, one, "One").json()
    pair(computer, two, "Two")
    assert computer.delete(f"/api/devices/{first['id']}").status_code == 204
    assert one.get("/api/items").status_code == 401 and two.get("/api/items").status_code == 200
    assert computer.delete(f"/api/devices/{first['id']}").status_code == 404
    pair(computer, two, "Two again")                       # same phone, so it replaces itself
    assert [d["name"] for d in computer.get("/api/devices").json()["devices"]] == ["Two again"]


@sc("SC-054-05")
def test_the_key_is_never_stored(app, computer, tmp_path):
    phone = a_phone(app)
    pair(computer, phone)
    key = phone.cookies[COOKIE]
    data = tmp_path / "data"
    assert key not in (data / "config" / "devices.json").read_text()
    assert (data / "config" / "devices.json").stat().st_mode & 0o077 == 0 or __import__("os").name == "nt"
    assert "hash" not in computer.get("/api/devices").text
    w = app.state.world
    assert "devices" not in git(w, "ls-files") and git(w, "status", "--porcelain").strip() == ""
    assert "config" not in " ".join(getattr(backup, "LOG_DIRS_WITH_PHOTOS", ()))
    restarted = Devices(data)
    assert restarted.knows(key) and not restarted.knows(key + "x") and not restarted.knows(None) and not restarted.knows("")
    (data / "config" / "devices.json").write_text("{broken")
    assert not Devices(data).knows(key)                    # unreadable lets nobody in


@sc("SC-054-06")
def test_phones_cant_do_what_belongs_to_the_computer(app, computer):
    phone = a_phone(app)
    me = pair(computer, phone).json()["id"]
    calls = [("GET", "/api/devices"), ("POST", "/api/devices/code"), ("DELETE", f"/api/devices/{me}"), ("POST", "/api/admin/rebuild"),
             ("POST", "/api/admin/seed"), ("POST", "/api/storage/blobs/prune"), ("POST", "/api/storage/archive"),
             ("POST", "/api/storage/compact"), ("POST", "/api/storage/sync/configure"), ("POST", "/api/storage/sync/push"),
             ("PATCH", "/api/reminders/config"), ("POST", "/api/reminders/dispatch"), ("PUT", "/api/labels/base"),
             ("POST", "/api/setup/leave-sample")]
    for method, path in calls:
        r = phone.request(method, path, json={})
        assert (r.status_code, r.json()["error"]) == (403, "computer_only"), path
    for path in ("/api/storage/stats", "/api/labels/base", "/api/reminders"):
        assert phone.get(path).status_code == 200, path
    agent = {"Authorization": "Bearer agent-token"}
    assert a_phone(app).get("/api/devices", headers=agent).status_code == 403


@sc("SC-054-07")
def test_a_paired_phone_still_passes_the_old_guard(app, computer):
    phone = a_phone(app)
    pair(computer, phone)
    key = {"Cookie": f"{COOKIE}={phone.cookies[COOKIE]}"}
    bare = TestClient(app, base_url=PHONE)
    assert bare.post("/api/items", json={"name": "X"}, headers=key).json()["error"] == "forbidden_origin"
    for bad in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://other.ts.net"}):
        assert phone.post("/api/items", json={"name": "X"}, headers=bad).json()["error"] == "forbidden_origin"
    assert phone.post("/api/items", json={"name": "X"}, headers={"Origin": PHONE}).status_code == 201
    assert phone.get("/api/items", headers={"Host": "attacker.example"}).json()["error"] == "bad_host"
    code = computer.post("/api/devices/code").json()["code"]
    assert bare.post("/api/devices/pair", json={"code": code}).json()["error"] == "forbidden_origin"
    assert bare.get("/api/items", headers={"Authorization": "Bearer agent-token"}).status_code == 200
    assert bare.get("/api/items", headers={"Authorization": "Bearer nope"}).status_code == 401


@sc("SC-054-07")
def test_the_code_comes_with_a_link_once_theres_an_address(computer):
    assert computer.post("/api/devices/code").json()["link"] is None
    computer.put("/api/labels/base", json={"base": PHONE})
    r = computer.post("/api/devices/code").json()
    assert r["link"] == f"{PHONE}/#/pair/{r['code']}" and r["expires_in"] == CODE_SECONDS
    assert computer.get("/api/devices").json() == {"devices": [], "address": PHONE, "reach": "ok"}


@sc("SC-054-08")
def test_it_can_be_installed(tmp_path):
    manifest = json.loads((WEB / "public" / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/" and manifest["id"] == "/"
    seen = set()
    for icon in manifest["icons"]:
        png = (WEB / "public" / icon["src"].lstrip("/")).read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        w, h = struct.unpack(">II", png[16:24])
        assert icon["sizes"] == f"{w}x{h}" and icon["type"] == "image/png"
        seen.add((w, icon["purpose"]))
    assert {(192, "any"), (512, "any"), (512, "maskable")} <= seen
    page = TestClient(create_app(tmp_path / "d", web_dist=WEB / "public", allowed_hosts=["*.ts.net"]), base_url=PHONE)
    for path in ("/sw.js", "/manifest.webmanifest"):       # the empty page and its parts answer before pairing
        assert page.get(path).headers["cache-control"] == "no-cache"
