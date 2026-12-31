"""Spec 065: several homes on one server. Each test talks to the whole server, through what a request meets first."""
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import threading
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lastseen import accounts as accounts_module
from lastseen import hosted
from lastseen.accounts import DAY, INVITE_SECONDS, Accounts, check_password, hash_password
from lastseen.backup import BackupError, _clone, export_archive, restore_archive
from lastseen.cli import main as cli
from lastseen.errors import DomainError
from lastseen.hosted import COOKIE, Front, Limit, network_of
from lastseen.photos import find_blob, store_photo
from lastseen.seed import seed
from lastseen.service import World
from lastseen.worldrepo import GIT_IDENTITY

sc = pytest.mark.scenario
ADDRESS = "https://home.example.com"
H = {"X-Lastseen": "1"}
PASSWORD = "four green umbrellas"


@pytest.fixture(autouse=True, scope="module")
def quick():
    """Passwords are slow to check on purpose. Not here."""
    was, accounts_module._N = accounts_module._N, 2 ** 4
    yield
    accounts_module._N = was


@pytest.fixture(autouse=True)
def own_tmp(monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", None)               # `lastseen host` sets it for its process


@pytest.fixture
def clock():
    class Clock:
        t = 1_800_000_000.0

        def __call__(self):
            return self.t
    return Clock()


@pytest.fixture
def front(tmp_path, clock):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><html><head><script>var a = 1;</script></head><body></body></html>")
    (dist / "assets" / "app-1.js").write_text("1")
    f = Front(tmp_path / "srv", ADDRESS, web_dist=dist, clock=clock)
    yield f
    f.close()


def browser(front, **more) -> TestClient:
    return TestClient(front, base_url=ADDRESS, headers=H, **more)


def join(front, login, name=None, code=None) -> TestClient:
    b = browser(front)
    r = b.post("/api/account/join", json={"code": code or front.accounts.invite(), "login": login, "name": name or login.title(), "password": PASSWORD})
    assert r.status_code == 201, r.text
    return b


def phone(front, person, name="Pixel") -> TestClient:
    code = person.post("/api/devices/code").json()["code"]
    r = browser(front).post("/api/devices/pair", json={"code": code, "name": name, "app": True})
    assert r.status_code == 201, r.text
    p = browser(front)
    p.headers["Authorization"] = f"Bearer {r.json()['key']}"
    return p


def _png(colour: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 64), colour).save(out, "PNG")
    return out.getvalue()


# ── who gets in ─────────────────────────────────────────────────────────────
@sc("SC-065-01")
def test_nothing_without_signing_in(front):
    b = browser(front)
    for path in ("/api/items", "/api/changes", "/api/account", "/api/photos/" + "a" * 64, "/api/none"):
        assert (b.get(path).status_code, b.get(path).json()["error"]) == (401, "signed_out"), path
    assert b.post("/api/items", json={"name": "x"}).status_code == 401
    for wrong in ("Bearer x", "Bearer h0123456789abcdef.key", "Bearer ../../etc.key", "Bearer .", "Basic abc"):
        assert b.get("/api/items", headers={"Authorization": wrong}).status_code == 401, wrong
    assert b.get("/api/items", headers={"Cookie": f"{COOKIE}=nothing"}).status_code == 401
    assert b.get("/api/health").json() == {"ok": True, "api": 1, "shape": 3, "hosted": True}
    assert not (front.folder / "homes").exists()


@sc("SC-065-01")
def test_an_invitation_works_once_and_a_week(front, clock):
    code = front.accounts.invite()
    a = join(front, "sam", code=code)
    assert a.get("/api/account").json()["owner"] is True
    again = browser(front).post("/api/account/join", json={"code": code, "login": "eve", "name": "Eve", "password": PASSWORD})
    assert (again.status_code, again.json()["error"]) == (403, "bad_invite")
    late = front.accounts.invite()
    clock.t += INVITE_SECONDS + 1
    assert browser(front).post("/api/account/join", json={"code": late, "login": "eve", "name": "Eve", "password": PASSWORD}).status_code == 403


@sc("SC-065-01")
def test_a_refused_join_leaves_the_invitation(front):
    join(front, "sam")
    code = front.accounts.invite()
    ask = lambda **k: browser(front).post("/api/account/join", json={"code": code, "login": "eve", "name": "Eve", "password": PASSWORD} | k)      # noqa: E731
    assert ask(login="SAM ").json()["error"] == "login_taken"
    for bad in ("short", "aaaaaaaaaaaa", "eve12345678"[:9]):
        assert ask(password=bad).status_code == 422
    assert "nope nope" not in ask(password="nope nope").text                                   # what was typed isn't said back
    assert ask().status_code == 201


@sc("SC-065-02")
def test_signing_in_and_out(front, clock):
    a = join(front, "sam@example.com", "Sam")
    cookie = a.cookies.jar.__iter__().__next__()
    assert cookie.secure and cookie.name == "__Host-lastseen" and cookie.has_nonstandard_attr("HttpOnly")
    b = browser(front)
    wrong = b.post("/api/account/sign-in", json={"login": "sam@example.com", "password": "not this one"})
    nobody = b.post("/api/account/sign-in", json={"login": "nobody", "password": "not this one"})
    assert (wrong.status_code, wrong.json()) == (403, nobody.json())                           # the same, so names can't be looked up
    r = b.post("/api/account/sign-in", json={"login": " Sam@Example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["name"] == "Sam" and PASSWORD not in r.text
    assert b.get("/api/items").status_code == 200
    kept = dict(b.cookies)
    assert b.post("/api/account/sign-out").status_code == 204
    assert browser(front, cookies=kept).get("/api/items").status_code == 401                   # not only forgotten by the browser
    assert a.get("/api/items").status_code == 200
    for _ in range(3):
        clock.t += 29 * DAY
        assert a.get("/api/items").status_code == 200                                          # used, so it stays
    clock.t += 31 * DAY
    assert a.get("/api/items").status_code == 401


@sc("SC-065-02")
def test_a_new_password_signs_the_others_out(front):
    a = join(front, "sam")
    b = browser(front)
    b.post("/api/account/sign-in", json={"login": "sam", "password": PASSWORD})
    assert a.post("/api/account/password", json={"old": "wrong one", "new": "seven blue kettles"}).status_code == 403
    assert a.post("/api/account/password", json={"old": PASSWORD, "new": "seven blue kettles"}).status_code == 204
    assert (a.get("/api/account").status_code, b.get("/api/account").status_code) == (200, 401)
    assert b.post("/api/account/sign-in", json={"login": "sam", "password": PASSWORD}).status_code == 403
    assert b.post("/api/account/sign-in", json={"login": "sam", "password": "seven blue kettles"}).status_code == 200


@sc("SC-065-02")
def test_guessing_is_slowed_down(front):
    join(front, "sam")
    b = browser(front, client=("10.0.0.1", 5000))
    said = [b.post("/api/account/sign-in", json={"login": f"x{i}", "password": "guess"}, headers={"X-Forwarded-For": f"8.8.8.{i}, 1.2.3.4"}).status_code for i in range(25)]
    assert said == [403] * 20 + [429] * 5                                                      # what the caller says of itself doesn't count
    many = [b.post("/api/account/sign-in", json={"login": "sam", "password": "guess"}, headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(35)]
    assert many == [403] * 30 + [429] * 5
    assert b.post("/api/devices/pair", json={"code": "AAAAAAAA", "app": True}, headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 429


@sc("SC-065-02")
def test_only_a_proxy_nearby_is_believed():
    said = {b"x-forwarded-for": b"6.6.6.6, 7.7.7.7"}
    assert network_of({"client": ("172.18.0.2", 1)}, said) == "7.7.7.7"
    assert network_of({"client": ("203.0.113.9".replace("203.0.113", "93.184.216"), 1)}, said) == "93.184.216.9"
    assert network_of({"client": ("127.0.0.1", 1)}, {b"x-forwarded-for": b"2a00:1450:4001:81b::200e"}) == "2a00:1450:4001:81b::/64"
    assert network_of({"client": ("127.0.0.1", 1)}, {b"x-forwarded-for": b"junk"}) == "127.0.0.1"
    clock = [0.0]
    limit = Limit(2, 10, lambda: clock[0])
    assert [limit.ok("a"), limit.ok("a"), limit.ok("a"), limit.ok("b")] == [True, True, False, True]
    clock[0] = 10
    assert limit.ok("a")


@sc("SC-065-02")
def test_what_is_kept_opens_nothing(front, monkeypatch):
    a = join(front, "sam")
    code = front.accounts.invite()
    kept = b"".join(p.read_bytes() for p in front.folder.glob("accounts.db*"))
    for secret in (PASSWORD, code, a.cookies[COOKIE]):
        assert secret.encode() not in kept
    old = hash_password("x")
    monkeypatch.setattr(accounts_module, "_N", 2 ** 5)                                         # an older one still opens after it's made harder
    new = hash_password("x")
    assert old.startswith("scrypt$16$") and new.startswith("scrypt$32$")
    assert check_password("x", old) and check_password("x", new) and not check_password("y", old)


# ── each home by itself ─────────────────────────────────────────────────────
@sc("SC-065-03")
def test_two_homes_never_meet(front):
    a, b = join(front, "sam"), join(front, "kim")
    thing = a.post("/api/items", json={"name": "Secret diary"}).json()
    picture = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(picture, "PNG")
    sha = a.post("/api/photos", files={"file": ("p.png", picture.getvalue(), "image/png")}).json()["sha"]
    assert a.get(f"/api/photos/{sha}").status_code == 200
    for path in (f"/api/items/{thing['id']}", f"/api/photos/{sha}", f"/api/commits/{thing['commit']}"):
        assert b.get(path).status_code == 404, path
    assert b.get("/api/items").json() == [] and "diary" not in b.get("/api/changes").text and "diary" not in b.get("/api/search", params={"q": "diary"}).json()["results"].__str__()
    assert b.patch(f"/api/items/{thing['id']}", json={"notes": "x"}).status_code == 404
    assert b.post(f"/api/commits/{thing['commit']}/undo").status_code == 404
    pa, pb = phone(front, a), phone(front, b)
    assert len(pa.get("/api/changes").json()["items"]) == 1 and pb.get("/api/changes").json()["items"] == []
    ka, kb = (p.headers["Authorization"].removeprefix("Bearer ") for p in (pa, pb))
    mixed = f"{kb.split('.')[0]}.{ka.split('.', 1)[1]}"                                         # his key, for the other home
    assert browser(front).get("/api/changes", headers={"Authorization": f"Bearer {mixed}"}).status_code == 401
    both = browser(front, cookies=dict(a.cookies))
    assert both.get("/api/items", headers={"Authorization": f"Bearer {kb}"}).json() == []       # a key says whose it is, and the cookie nothing more


@sc("SC-065-03")
def test_at_the_same_time(front):
    people = [join(front, f"p{i}") for i in range(4)]
    failed = []

    def work(i, person):
        for n in range(6):
            r = person.post("/api/items", json={"name": f"Thing {i} {n}"})
            if r.status_code != 201:
                failed.append(r.text)
    threads = [threading.Thread(target=work, args=x) for x in enumerate(people)]
    [t.start() for t in threads], [t.join(60) for t in threads]
    assert not failed
    for i, person in enumerate(people):
        assert sorted(t["name"] for t in person.get("/api/items").json()) == [f"Thing {i} {n}" for n in range(6)]


@sc("SC-065-03")
def test_only_a_few_homes_are_open_and_none_that_is_in_use(tmp_path):
    f = Front(tmp_path / "srv", ADDRESS, web_dist=tmp_path, most=2)
    try:
        people = [join(f, f"p{i}") for i in range(4)]
        for i, p in enumerate(people):
            p.post("/api/items", json={"name": f"Thing {i}"})
        assert len(f.homes._open) == 2
        for i, p in enumerate(people):
            assert [t["name"] for t in p.get("/api/items").json()] == [f"Thing {i}"]
        homes = [h["id"] for h in f.accounts.homes()]
        taken = [f.homes.take(h) for h in homes]
        assert len(f.homes._open) == 4 and all(h.world.summary() for h in taken)
        [f.homes.leave(h) for h in taken]
        with pytest.raises(ValueError):
            f.homes.path("../other")
    finally:
        f.close()


# ── what a server doesn't do for you ────────────────────────────────────────
@sc("SC-065-04")
def test_the_servers_own_files_are_out_of_reach(front):
    a = join(front, "sam")
    refused = [("POST", "/api/admin/seed"), ("POST", "/api/admin/rebuild"), ("GET", "/api/storage/stats"), ("POST", "/api/storage/sync/configure"),
               ("POST", "/api/storage/archive"), ("PUT", "/api/backup"), ("GET", "/api/backup"), ("GET", "/api/system/access"), ("GET", "/api/context/setup"),
               ("PATCH", "/api/reminders/config"), ("POST", "/api/reminders/dispatch"), ("PUT", "/api/labels/base"), ("POST", "/api/setup/leave-sample")]
    for method, path in refused:
        r = a.request(method, path, json={})
        assert (r.status_code, r.json()["error"]) == (403, "not_hosted"), path
    home = front.homes.take(front.accounts.homes()[0]["id"])
    where, reads = str(front.folder), [r.path for r in home.app.routes if "GET" in (getattr(r, "methods", None) or ()) and r.path.startswith("/api/") and "{" not in r.path]
    front.homes.leave(home)
    assert len(reads) > 40
    for path in reads:
        r = a.get(path, params={"q": "x"})
        assert where not in r.text and r.status_code < 500, path                                # no answer says where things are kept
    assert a.get("/api/labels/base").json()["base"] == ADDRESS


@sc("SC-065-04")
def test_another_site_cannot_write(front):
    a = join(front, "sam")
    for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"X-Lastseen": "0"}, {"Origin": "null"}):
        for path, body in (("/api/items", {"name": "x"}), ("/api/account/sign-out", None), ("/api/account/invites", None)):
            assert a.post(path, json=body, headers=headers).status_code == 403, (path, headers)
    assert a.post("/api/items", json={"name": "x"}, headers={"Origin": ADDRESS}).status_code == 201
    assert TestClient(front, base_url="https://evil.example", headers=H).get("/api/health").status_code == 400
    assert TestClient(front, base_url="http://127.0.0.1:8000").get("/api/health").status_code == 200
    assert TestClient(front, base_url="http://127.0.0.1:8000", headers=H).get("/api/items").status_code == 400


@sc("SC-065-04")
def test_too_much_is_refused(front, monkeypatch):
    a = join(front, "sam")
    monkeypatch.setattr(hosted, "MAX_BODY", 200_000)
    assert a.post("/api/photos", content=b"x" * 200_001).status_code == 413

    def drip():
        yield b"x" * 10
    r = a.post("/api/items", content=drip(), headers={"Content-Type": "application/json"})      # doesn't say how long it is
    assert (r.status_code, r.json()["error"]) == (411, "length_required")
    front.quota = 0
    assert a.post("/api/photos", content=b"x" * 150_000).json()["error"] == "home_full"
    front.quota = front.homes.take(front.accounts.by_login("sam")["home"]).used() - 1
    assert a.post("/api/items", json={"name": "Small"}).status_code == 201


@sc("SC-065-04")
def test_the_page(front):
    r = browser(front).get("/")
    assert r.status_code == 200 and '<meta name="lastseen-hosted" content="1"' in r.text
    policy = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in policy and re.search(r"script-src 'self' 'sha256-[\w+/]+=*';", policy)
    assert r.headers["cache-control"] == "no-cache" and "max-age" in r.headers["strict-transport-security"]
    assert "immutable" in browser(front).get("/assets/app-1.js").headers["cache-control"]
    for path in ("/none", "/../accounts.db", "/%2e%2e/%2e%2e/srv/accounts.db", "/docs", "/openapi.json"):
        assert browser(front).get(path).status_code == 404, path
    assert join(front, "sam").get("/api/items").headers["cache-control"] == "no-store"


# ── people and phones ───────────────────────────────────────────────────────
@sc("SC-065-05")
def test_the_owner_invites_and_removes(front):
    a = join(front, "sam", "Sam")
    code = a.post("/api/account/invites").json()
    assert code["link"] == f"{ADDRESS}/#/join/{code['code']}"
    b = join(front, "kim", " sam ", code["code"])                                               # the same home, and a name of their own
    a.post("/api/items", json={"name": "Umbrella"})
    assert [i["name"] for i in b.get("/api/items").json()] == ["Umbrella"]
    b.post("/api/items", json={"name": "Kite"})
    assert b.get("/api/commits").json()["commits"][0]["by"] == "sam 2"
    assert "login" not in b.get("/api/account").json()["people"][0]                             # how someone else signs in isn't yours to know
    for ask in (b.post("/api/account/invites"), b.delete(f"/api/account/people/{a.get('/api/account').json()['id']}"), b.get("/api/account/export")):
        assert (ask.status_code, ask.json()["error"]) == (403, "not_owner")
    bs, mine = phone(front, b, "Kim's"), phone(front, a, "Sam's")
    who = b.get("/api/account").json()["id"]
    assert a.delete(f"/api/account/people/{who}").status_code == 204
    assert (b.get("/api/items").status_code, bs.get("/api/items").status_code, mine.get("/api/items").status_code) == (401, 401, 200)
    assert a.delete(f"/api/account/people/{a.get('/api/account').json()['id']}").status_code == 404      # not yourself
    other = join(front, "eve")
    assert other.delete(f"/api/account/people/{who}").status_code == 404


@sc("SC-065-06")
def test_the_phone_app_pairs_with_a_home(front):
    a = join(front, "sam")
    made = a.post("/api/devices/code").json()
    assert made["link"] == f"{ADDRESS}/#/pair/{made['code']}"
    pair = lambda **k: browser(front).post("/api/devices/pair", json={"code": made["code"], "name": "Pixel", "app": True} | k)      # noqa: E731
    assert pair(app=False).json()["error"] == "sign_in_instead"
    assert pair(code="AAAA-AAAA").status_code == 403
    key = pair().json()["key"]
    assert pair().status_code == 403                                                            # once
    p = browser(front)
    p.headers["Authorization"] = f"Bearer {key}"
    assert p.post("/api/items", json={"name": "Lamp"}).status_code == 201
    assert a.get("/api/commits").json()["commits"][0]["by"] == "Pixel"
    assert p.get("/api/changes").json()["full"] is True
    for path in ("/api/devices", "/api/account"):
        assert p.get(path).status_code in (401, 403)                                            # a phone isn't a person signed in
    assert p.post("/api/devices/code").status_code == 403 and p.post("/api/account/invites").status_code == 401
    device = a.get("/api/devices").json()["devices"][0]
    assert a.delete(f"/api/devices/{device['id']}").status_code == 204 and p.get("/api/changes").status_code == 401


# ── in and out ──────────────────────────────────────────────────────────────
@sc("SC-065-07")
def test_a_home_moves_from_a_computer_to_the_server_and_back(tmp_path, monkeypatch, capsys):
    mine = World(tmp_path / "mine")
    seed(mine)
    things, head = len(mine.store.items()), mine.repo.head()
    mine.store.close()
    export_archive(tmp_path / "mine", tmp_path / "home.tar.gz")
    monkeypatch.setenv("LASTSEEN_HOST_DATA", str(tmp_path / "srv"))
    monkeypatch.setenv("LASTSEEN_HOST_ADDRESS", ADDRESS)
    cli(["host", "import", str(tmp_path / "home.tar.gz")])
    code = re.search(r"#/join/(\S+)", capsys.readouterr().out)[1]
    f = Front(tmp_path / "srv", ADDRESS, web_dist=tmp_path)
    try:
        a = join(f, "sam", code=code)
        assert len(a.get("/api/items").json()) == things and a.get("/api/account").json()["owner"]
        a.post("/api/items", json={"name": "Added there"})
        r = a.get("/api/account/export")
        assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
        assert not list((tmp_path / "srv" / "tmp").rglob("*.tar.gz"))                                 # nothing of it is left on the server
        cli(["host", "list"])
        assert "Sam (sam, owner)" in capsys.readouterr().out
        cli(["host", "backup", str(tmp_path / "copies")])
    finally:
        f.close()
    (tmp_path / "back.tar.gz").write_bytes(r.content)
    restore_archive(tmp_path / "back.tar.gz", tmp_path / "back")
    again = World(tmp_path / "back")
    assert len(again.store.items()) == things + 1 and head in again.repo.git("log", "--format=%H")
    again.store.close()
    [copy] = (tmp_path / "copies").iterdir()
    assert sorted(p.suffix for p in copy.iterdir()) == [".db", ".gz"]
    kept = Accounts(copy)
    assert kept.by_login("sam")["name"] == "Sam"
    kept.close()


@sc("SC-065-07")
def test_the_command_line_says_what_is_wrong(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("LASTSEEN_HOST_DATA", raising=False)
    monkeypatch.delenv("LASTSEEN_HOST_ADDRESS", raising=False)
    at = ["host", "--folder", str(tmp_path / "srv")]
    for argv, said in ((["host", "list"], "--folder"), ([*at, "serve"], "--address"), ([*at, "--address", "http://x.example", "serve"], "https://"),
                       ([*at, "invite", "--home", "h0"], "No home"), ([*at, "password", "sam"], "Nobody"),
                       ([*at, "backup", str(tmp_path / "srv" / "b")], "outside")):
        with pytest.raises(SystemExit) as stop:
            cli(argv)
        assert said in str(stop.value), argv
    cli([*at, "invite"])
    code = re.search(r"Invitation: (\S+)", capsys.readouterr().out)[1]
    f = Front(tmp_path / "srv", ADDRESS, web_dist=tmp_path)
    try:
        a = join(f, "sam", code=code)
        answers = iter(["nine red bicycles"] * 2)
        monkeypatch.setattr("lastseen.host_cli.getpass", lambda _: next(answers))
        cli([*at, "password", "sam"])
        assert a.get("/api/account").status_code == 401
        assert browser(f).post("/api/account/sign-in", json={"login": "sam", "password": "nine red bicycles"}).status_code == 200
    finally:
        f.close()


@sc("SC-065-08")
def test_local_is_as_it_was(client):
    assert client.get("/api/account").status_code == 404 and "hosted" not in client.get("/api/health").json()
    code = "import sys, lastseen.main; print('lastseen.hosted' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, env={"LASTSEEN_DATA": str(client.app.state.world.data_dir), "PATH": "/usr/bin:/bin"})
    assert out.stdout.strip() == "False", out.stderr


# ── what the review found ───────────────────────────────────────────────────
def _held(front, person, path, body: bytes, before_the_rest, **headers):
    """A request whose body arrives in two halves, with something happening in between."""
    import anyio
    sent, parts = [], [body[:5], body[5:]]
    cookie = "; ".join(f"{k}={v}" for k, v in person.cookies.items())
    scope = {"type": "http", "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"", "scheme": "https", "http_version": "1.1",
             "client": ("127.0.0.1", 1), "server": ("home.example.com", 443), "root_path": "",
             "headers": [(b"host", b"home.example.com"), (b"cookie", cookie.encode()), (b"x-lastseen", b"1"), (b"content-type", b"application/json"),
                         (b"content-length", str(len(body)).encode()), *((k.encode(), v.encode()) for k, v in headers.items())]}

    async def receive():
        if not parts:
            await anyio.sleep_forever()
        if len(parts) == 1:
            await anyio.to_thread.run_sync(before_the_rest)
        part = parts.pop(0)
        return {"type": "http.request", "body": part, "more_body": bool(parts)}

    async def send(m):
        sent.append(m)
    anyio.run(front, scope, receive, send)
    return sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:])


@sc("SC-065-05")
def test_what_a_removed_person_began_does_not_let_them_back(front):
    a = join(front, "sam")
    b = join(front, "kim", code=a.post("/api/account/invites").json()["code"])
    who = b.get("/api/account").json()["id"]
    status, body = _held(front, b, "/api/devices/code", b'{"a": 1234567}', lambda: a.delete(f"/api/account/people/{who}"), **{"x-lastseen-op": "o" * 20})
    assert status == 201                                                                        # it was theirs to ask when they asked
    r = browser(front).post("/api/devices/pair", json={"code": json.loads(body)["code"], "name": "P", "app": True})
    assert r.status_code == 403 and a.get("/api/devices").json()["devices"] == []
    c = join(front, "eve", code=a.post("/api/account/invites").json()["code"])
    p = phone(front, c)
    front.accounts.remove(front.accounts.by_login("sam")["home"], front.accounts.by_login("eve")["id"])      # and their phones couldn't be removed just then
    assert p.get("/api/changes").status_code == 401


@sc("SC-065-03")
def test_a_backup_with_a_link_in_it_is_refused(tmp_path):
    w = World(tmp_path / "mine")
    w.create_item({"name": "Lamp"})
    git = lambda *a: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=tmp_path / "mine" / "world", check=True, capture_output=True, text=True)      # noqa: E731
    w.store.close()
    git("config", "core.symlinks", "true")
    (tmp_path / "mine" / "world" / "items" / "theirs.yaml").symlink_to("/etc/hostname")
    git("add", "-A"), git("commit", "-qm", "item: add Theirs")
    bundle = tmp_path / "w.bundle"
    git("bundle", "create", str(bundle), "--all")
    with pytest.raises(BackupError, match="plain file"):
        _clone(bundle, tmp_path / "there")
    assert not list((tmp_path / "there").glob("items/*"))
    assert "core.symlinks=false" in GIT_IDENTITY                                                # and an older commit can't bring one back either


@sc("SC-065-04")
def test_a_small_file_cannot_take_all_the_memory(front):
    a = join(front, "sam")
    bomb = io.BytesIO()
    Image.new("1", (13_000, 13_000)).save(bomb, "PNG")
    for path in ("/api/photos", "/api/closet/digitise"):
        r = a.post(path, files={"file": ("p.png", bomb.getvalue(), "image/png")})
        assert (r.status_code, r.json()["error"]) == (413, "photo_too_large")
    for size, how in (((65_000, 2_700), {}), ((9_000, 9_000), {"progressive": True})):
        jpeg = io.BytesIO()
        Image.new("L", size).save(jpeg, "JPEG", **how)
        assert a.post("/api/photos", files={"file": ("p.jpg", jpeg.getvalue(), "image/jpeg")}).status_code == 413
    big = io.BytesIO()                      # what a phone calls 64 megapixels
    Image.new("RGB", (9_248, 6_944), "red").save(big, "JPEG")
    assert max(a.post("/api/photos", files={"file": ("p.jpg", big.getvalue(), "image/jpeg")}).json()[k] for k in ("width", "height")) == 2560
    assert browser(front).post("/api/account/sign-in", content=b" " * 20_000).status_code == 413


@sc("SC-065-07")
def test_a_download_leaves_nothing_behind(front):
    a = join(front, "sam")
    a.post("/api/items", json={"name": "Umbrella"})
    for headers in ({"Range": "bytes=zz"}, {"Range": "bytes=999999999-"}, {"Range": "bytes=0-10"}, {}):
        r = a.get("/api/account/export", headers=headers)
        assert r.status_code == 200 and r.content[:2] == b"\x1f\x8b"
        assert not list((front.folder / "tmp").iterdir()) and not front._sending
    front._sending.add(front.accounts.by_login("sam")["home"])
    assert a.get("/api/account/export").status_code == 409


@sc("SC-065-04")
def test_what_git_says_stays_on_the_server(front):
    a = join(front, "sam")
    a.post("/api/items", json={"name": "Umbrella"})
    world = front.homes.take(front.accounts.by_login("sam")["home"]).world

    def fails(*_a, **_k):
        from lastseen.worldrepo import WorldWriteError
        raise WorldWriteError(f"fatal: {front.folder}/index.lock")
    world.repo.transaction = fails
    r = a.post("/api/items", json={"name": "Kite"})
    assert r.status_code == 503 and str(front.folder) not in r.text


@sc("SC-065-04")
def test_photos_nothing_uses_go_by_themselves(front, client, monkeypatch):
    from lastseen.jobs import JobRunner
    join(front, "sam").get("/api/items")
    home = front.homes.take(front.accounts.by_login("sam")["home"])
    shas = [store_photo(home.world.blobs, _png(c))["sha"] for c in ("red", "blue")]
    home.world.create_item({"name": "Lamp", "photo": shas[0]})
    for sha in shas:
        os.utime(find_blob(home.world.blobs, sha), (1, 1))
    monkeypatch.setattr("lastseen.jobs.nightly_due", lambda last, t: True)                    # it ran when the home opened, and tonight is far
    end = time.time() + 20
    while find_blob(home.world.blobs, shas[1]) and time.time() < end:
        home.jobs._clock()
        time.sleep(0.2)
    assert find_blob(home.world.blobs, shas[0]) and not find_blob(home.world.blobs, shas[1])
    assert not JobRunner(client.app.state.world)._due("clean", {})
