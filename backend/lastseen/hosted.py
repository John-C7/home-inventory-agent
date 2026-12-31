"""lastseen for several homes on one server (spec 065, ADR-0037). Local stays the default: nothing here runs unless you start it with
`lastseen host serve`.

`Front` is all that a request meets. It settles who is asking (a session cookie in a browser, a key in the phone app), and hands the
request to that person's home: the same app as on your own computer (`api.create_app`), with its own folder, git history, SQLite file
and photos. No query ever spans two homes, because no process object does.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import logging
import re
import shutil
import tempfile
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from html.parser import HTMLParser
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import phone_api
from .accounts import SESSION_LONGEST, Accounts
from .api import create_app
from .backup import BackupError, export_archive
from .changes import PHONE_SHAPE
from .devices import CODE_SECONDS, tidy_code
from .errors import DomainError
from .guard import (BAD_HOST, FORBIDDEN, HOME_SCOPE, LOOPBACK, PAIR, SAFE_METHODS, SIGNED_OUT, _refuse, bearer, foreign_write, split_host)
from .util import now
from .vision import Vision

log = logging.getLogger("lastseen.hosted")
COOKIE = "__Host-lastseen"
HOME_ID = re.compile(r"h[0-9a-f]{16}")
MAX_BODY = 25 * 1024 * 1024                 # a photo is 20 MB at most
MAX_FORM = 10 * 1024                        # a name and a password, before anyone is known
MAX_OPEN = 24                               # homes kept ready at once; each takes a few MB and half a second to open
QUOTA = 5 * 1024 ** 3
TOO_LARGE = {"error": "too_large", "detail": "That's too large. A photo can be 20 MB."}
TOO_OFTEN = {"error": "slow_down", "detail": "Too many tries. Wait a few minutes, then try again."}
NO_LENGTH = {"error": "length_required", "detail": "Say how long it is first."}
FULL = {"error": "home_full", "detail": "This home has used all the space it has on this server."}
SECURITY = [
    (b"strict-transport-security", b"max-age=31536000"), (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"), (b"x-frame-options", b"DENY"), (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"geolocation=(), microphone=()"),
]


class _Scripts(HTMLParser):
    found: list[str]
    inside = False

    def handle_starttag(self, tag, attrs):
        self.inside = tag == "script" and "src" not in dict(attrs)
        if self.inside:
            self.found.append("")

    def handle_data(self, data):
        if self.inside:
            self.found[-1] += data

    def handle_endtag(self, tag):
        self.inside = False


def _inline_scripts(html: str) -> list[str]:
    """The scripts written in our own page: the policy lets only these run."""
    p = _Scripts()
    p.found = []
    p.feed(html)
    p.close()
    return p.found


class Limit:
    """At most `most` tries in `seconds`, for each key. Remembered in memory: a restart forgives."""

    def __init__(self, most: int, seconds: float, clock: Callable[[], float] = time.monotonic):
        self.most, self.seconds, self.clock = most, seconds, clock
        self._tries: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def ok(self, key: str) -> bool:
        with self._lock:
            now_ = self.clock()
            tries = self._tries.setdefault(key, deque())
            self._tries.move_to_end(key)
            while tries and tries[0] <= now_ - self.seconds:
                tries.popleft()
            while len(self._tries) > 20_000:
                self._tries.popitem(last=False)
            if len(tries) >= self.most:
                return False
            tries.append(now_)
            return True

    def forgive(self, key: str) -> None:
        with self._lock:
            self._tries.pop(key, None)


class Home:
    def __init__(self, folder: Path, address: str, vision: Vision):
        self.folder = folder
        self.app = create_app(folder, web_dist=folder / "no-dashboard-here", address=address)
        self.world, self.devices, self.jobs = self.app.state.world, self.app.state.devices, self.app.state.jobs
        self.world._vision = vision                  # one copy of the models for everyone
        self.jobs.start()
        self.busy = 0
        self._used: tuple[float, int] | None = None

    def used(self) -> int:
        """Bytes in the home's folder, looked at once a minute at most."""
        if self._used is None or time.monotonic() - self._used[0] > 60:
            self._used = (time.monotonic(), size_of(self.folder))
        return self._used[1]

    def close(self) -> None:
        self.jobs.stop()
        self.world.store.close()


def size_of(folder: Path) -> int:
    total = 0
    for p in folder.rglob("*"):
        try:
            total += p.stat().st_size if p.is_file() else 0
        except OSError:                              # it went away meanwhile
            pass
    return total


class Homes:
    """The homes that are open. Which one is asked for only ever comes from an account or a phone's key, never from a request's words."""

    def __init__(self, folder: Path, address: str, most: int = MAX_OPEN, on_code: Callable[[str, str], None] = lambda home, code: None):
        self.folder, self.address, self.most, self.on_code = Path(folder), address, most, on_code
        self.vision = Vision(self.folder.parent / "models")
        self._open: OrderedDict[str, Home] = OrderedDict()
        self._lock = threading.Lock()
        self._opening: dict[str, threading.Lock] = {}

    def path(self, home: str) -> Path:
        if not HOME_ID.fullmatch(home):
            raise ValueError(f"not a home's id: {home!r}")
        return self.folder / home

    def take(self, home: str) -> Home:
        """Open it if it isn't, and keep it open until `leave`. Waits for the disk: not for the event loop."""
        with self._lock:
            gate = self._opening.setdefault(home, threading.Lock())
        with gate:
            with self._lock:
                if found := self._open.get(home):
                    found.busy += 1
                    self._open.move_to_end(home)
                    return found
            made = Home(self.path(home), self.address, self.vision)
            made.devices.on_code = lambda code: self.on_code(home, code)
            with self._lock:
                made.busy = 1
                self._open[home] = made
                self._close_idle()
        return made

    def _close_idle(self) -> None:
        """Those that were idle longest, while there are too many. Not one that shows a pairing code: the code would go with it."""
        idle = [k for k, h in self._open.items() if not h.busy and not h.devices.has_code()]
        for k in idle[:max(0, len(self._open) - self.most)]:
            threading.Thread(target=self._open.pop(k).close, name="lastseen-close-home", daemon=True).start()

    def leave(self, home: Home) -> None:
        with self._lock:
            home.busy -= 1
            self._close_idle()

    def close(self) -> None:
        with self._lock:
            homes = list(self._open.values())
            self._open.clear()
        for h in homes:
            h.close()


class SignInIn(BaseModel):
    login: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1000)


class JoinIn(SignInIn):
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=80)


class PasswordIn(BaseModel):
    old: str = Field(min_length=1, max_length=1000)
    new: str = Field(min_length=1, max_length=1000)


class PairIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(default="Phone", max_length=80)
    app: StrictBool = False


class Once(FileResponse):
    """A file that goes when it's been sent, or when sending it ended in any other way. All of it: half of one would leave the rest here."""

    def __init__(self, path: Path, done: Callable[[], None], **how):
        super().__init__(path, **how)
        self.done = done

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__({**scope, "headers": [(k, v) for k, v in scope["headers"] if k.lower() not in (b"range", b"if-range")]}, receive, send)
        finally:
            await asyncio.to_thread(self.done)


class Front:
    def __init__(self, folder: Path, address: str, web_dist: Path | None = None, quota: int = QUOTA, most: int = MAX_OPEN,
                 clock: Callable[[], float] = time.time):
        parts = urlsplit(address)
        if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment or parts.username:
            raise ValueError("The address has to be like https://home.example.com, with nothing after it.")
        self.address, self.host = f"https://{parts.netloc.lower()}", parts.hostname.lower()
        self.folder, self.quota = Path(folder), quota
        self.accounts = Accounts(self.folder, clock)
        self.homes = Homes(self.folder / "homes", self.address, most, self._code)
        # By network: a guesser. By name: many guessers of one password, who also keep its owner out for these few minutes.
        self.per_net, self.per_login = Limit(20, 600), Limit(30, 600)
        self._codes: dict[str, tuple[str, float]] = {}      # a pairing code to the home that shows it
        self._codes_lock = threading.Lock()
        self._packing = threading.BoundedSemaphore(1)
        self._sending: set[str] = set()                     # homes whose file is being made or fetched
        self.site = self._site()
        self.web, self.page, self.policy = None, b"", b"default-src 'none'; frame-ancestors 'none'"
        dist = Path(web_dist or Path(__file__).resolve().parents[2] / "web" / "dist")
        if (dist / "index.html").exists():
            self.web = StaticFiles(directory=dist)
            html = (dist / "index.html").read_text(encoding="utf-8")
            self.page = html.replace("<head>", '<head>\n    <meta name="lastseen-hosted" content="1" />', 1).encode()
            own = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
                           for s in _inline_scripts(html))
            self.policy = (f"default-src 'self'; script-src 'self' {own}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                           "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'").encode()

    # ── a request ───────────────────────────────────────────────────────────
    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self._lifespan(receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})
        headers = {k.lower(): v for k, v in scope.get("headers") or []}
        send = _with_headers(send, [*SECURITY, (b"content-security-policy", self.policy)], private=scope["path"].startswith("/api/"))
        host = headers.get(b"host", b"").decode("latin-1")
        path, method, name = scope["path"], scope["method"].upper(), split_host(host)[0]
        if path == "/api/health" and name in (*LOOPBACK, self.host):       # a health check asks by a number
            return await JSONResponse({"ok": True, "api": phone_api.VERSION, "shape": PHONE_SHAPE, "hosted": True})(scope, receive, send)
        if name != self.host:
            return await _refuse(send, 400, BAD_HOST | {"detail": f"This lastseen answers at {self.address}."})
        if not path.startswith("/api/"):
            return await self._page(scope, receive, send)
        ours = path == PAIR or path.startswith("/api/account")
        most, length = MAX_FORM if ours else MAX_BODY, headers.get(b"content-length")
        if length is None and b"transfer-encoding" in headers:
            return await _refuse(send, 411, NO_LENGTH)
        if length is not None and (not length.isdigit() or int(length) > most):
            return await _refuse(send, 413, TOO_LARGE)
        size = int(length or 0)
        if method not in SAFE_METHODS and foreign_write(headers, host):
            return await _refuse(send, 403, FORBIDDEN)
        receive = _at_most(receive, most)
        net = network_of(scope, headers)
        scope = {**scope, "lastseen_net": net}
        if ours:
            return await self.site(scope, receive, send)
        who = await asyncio.to_thread(self._who, headers)
        if who is None:
            return await _refuse(send, 401, SIGNED_OUT)
        home = who.pop("open")
        try:
            if method not in (*SAFE_METHODS, "DELETE") and await asyncio.to_thread(self._full, home, size):
                return await _refuse(send, 507, FULL)
            await home.app({**scope, HOME_SCOPE: who}, receive, send)
        finally:
            self.homes.leave(home)

    def _full(self, home: Home, size: int) -> bool:
        """Small changes still go when it's just full, so that things can be put in order, but not for ever."""
        return (used := home.used()) > self.quota and (size > 10_000 or used > self.quota * 1.1)

    async def _lifespan(self, receive, send):
        while True:
            what = (await receive())["type"]
            if what == "lifespan.shutdown":
                await asyncio.to_thread(self.close)
            await send({"type": what + ".complete"})
            if what == "lifespan.shutdown":
                return

    def close(self) -> None:
        self.homes.close()
        self.accounts.close()

    def _who(self, headers: dict[bytes, bytes]) -> dict | None:
        """Whose request it is, with their home taken open. A phone app says so with its key, a browser with its cookie."""
        if (key := bearer(headers)) is not None:
            home_id, _, own = key.partition(".")
            if not own or not HOME_ID.fullmatch(home_id) or not self.accounts.has_home(home_id):
                return None
            home = self.homes.take(home_id)
            device = home.devices.who(own)
            if device is None or not self._still_here(device):
                self.homes.leave(home)
                return None
            return {"home": home_id, "name": device["name"], "device": device["id"], "account": None, "open": home}
        account = self.accounts.who(session_of(headers))
        return account and {"home": account["home"], "name": account["name"], "device": None, "account": account["id"], "open": self.homes.take(account["home"])}

    def _still_here(self, device: dict) -> bool:
        """Whoever paired it is still in the home. Asked each time, so nothing they began before they were removed lets them back."""
        return "account" not in device or self.accounts.account(device["account"]) is not None

    def _code(self, home: str, code: str) -> None:
        """A phone that has a pairing code can't say which home it's for, so it's noted when it's made. A home shows one at a time."""
        with self._codes_lock:
            t = time.monotonic()
            self._codes = {c: v for c, v in self._codes.items() if v[1] > t and v[0] != home}
            self._codes[code] = (home, t + CODE_SECONDS)

    async def _page(self, scope, receive, send):
        path = scope["path"]
        if self.web is None:
            return await Response("lastseen's pages aren't built. Run: make build\n", 503, media_type="text/plain")(scope, receive, send)
        if path in ("/", "/index.html"):
            return await Response(self.page, media_type="text/html", headers={"Cache-Control": "no-cache"})(scope, receive, send)
        try:
            answer = await self.web.get_response(path.lstrip("/"), scope)
        except StarletteHTTPException as exc:
            return await Response("There's nothing here.\n", exc.status_code, media_type="text/plain")(scope, receive, send)
        answer.headers["Cache-Control"] = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
        await answer(scope, receive, send)

    def _sent(self, home: str, folder: Path | None) -> None:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        with self._codes_lock:
            self._sending.discard(home)

    # ── accounts ────────────────────────────────────────────────────────────
    def _site(self) -> FastAPI:
        app, accounts = FastAPI(openapi_url=None, docs_url=None, redoc_url=None), self.accounts

        @app.exception_handler(DomainError)
        async def _domain(_: Request, exc: DomainError):
            return JSONResponse({"error": exc.code, "detail": exc.detail, **exc.extra}, exc.status)

        @app.exception_handler(RequestValidationError)
        async def _validation(_: Request, exc: RequestValidationError):
            field = str(exc.errors()[0]["loc"][-1])                # never what was typed: it may be a password
            return JSONResponse({"error": "validation_error", "detail": f"Check {field}.", "fields": [{"field": field, "message": "invalid"}]}, 422)

        @app.exception_handler(StarletteHTTPException)
        async def _http(request: Request, exc: StarletteHTTPException):
            return JSONResponse({"error": "not_found" if exc.status_code == 404 else "http_error", "detail": f"There's nothing at {request.url.path}."},
                                exc.status_code)

        @app.exception_handler(Exception)
        async def _crash(request: Request, exc: Exception):
            log.error("lastseen: %s %s failed", request.method, request.url.path, exc_info=exc)
            return JSONResponse({"error": "internal", "detail": "Something went wrong. Try again in a moment."}, 500)

        def token(request: Request) -> str | None:
            return request.cookies.get(COOKIE)

        def me(request: Request, owner: bool = False) -> dict:
            account = None if request.headers.get("authorization") else accounts.who(token(request))
            if account is None:
                raise DomainError(401, "signed_out", SIGNED_OUT["detail"])
            if owner and not account["owner"]:
                raise DomainError(403, "not_owner", "Only the owner of this home can do that.")
            return account

        def slow_down(request: Request, login: str | None = None) -> None:
            if not self.per_net.ok(request.scope["lastseen_net"]) or (login is not None and not self.per_login.ok(login.strip().lower()[:200])):
                raise DomainError(429, TOO_OFTEN["error"], TOO_OFTEN["detail"])

        def begin(response: Response, account: dict, session: str) -> dict:
            response.set_cookie(COOKIE, session, max_age=int(SESSION_LONGEST), path="/", secure=True, httponly=True, samesite="strict")
            return about(account)

        def about(account: dict) -> dict:
            return {k: account[k] for k in ("id", "login", "name", "owner")} | {"address": self.address}

        @app.get("/api/account")
        def account(request: Request):
            mine = me(request)
            return about(mine) | {"people": [p if mine["owner"] else {k: p[k] for k in ("id", "name", "owner")} for p in accounts.people(mine["home"])]}

        @app.post("/api/account/sign-in")
        def sign_in(body: SignInIn, request: Request, response: Response):
            slow_down(request, body.login)
            who, session = accounts.sign_in(body.login, body.password)
            self.per_login.forgive(who["login"])
            accounts.sign_out(token(request))                      # the one this browser had
            return begin(response, who, session)

        @app.post("/api/account/join", status_code=201)
        def join(body: JoinIn, request: Request, response: Response):
            slow_down(request)
            joined = accounts.join(body.code, body.login, body.name, body.password)
            accounts.sign_out(token(request))
            return begin(response, *joined)

        @app.post("/api/account/sign-out", status_code=204)
        def sign_out(request: Request, response: Response):
            accounts.sign_out(token(request))
            response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
            response.headers["Clear-Site-Data"] = '"cache"'

        @app.post("/api/account/password", status_code=204)
        def password(body: PasswordIn, request: Request):
            mine = me(request)
            slow_down(request, mine["login"])
            accounts.change_password(mine["id"], body.old, body.new, token(request))

        @app.post("/api/account/invites", status_code=201)
        def invite(request: Request):
            code = accounts.invite(me(request, owner=True)["home"])
            return {"code": code, "link": f"{self.address}/#/join/{code}"}

        @app.delete("/api/account/people/{who}", status_code=204)
        def remove(who: str, request: Request):
            home_id = me(request, owner=True)["home"]
            accounts.remove(home_id, who)
            home = self.homes.take(home_id)
            try:
                home.devices.remove_of(who)                        # their phones too, or they'd still be in
            finally:
                self.homes.leave(home)

        @app.get("/api/account/export")
        def export(request: Request):
            """All of the home in one file, which `make restore` puts back on your own computer."""
            home_id = me(request, owner=True)["home"]
            with self._codes_lock:
                if home_id in self._sending:
                    raise DomainError(409, "busy", "This home is being downloaded already.")
                self._sending.add(home_id)
            folder = None
            try:
                if not self._packing.acquire(blocking=False):
                    raise DomainError(503, "busy", "Another home is being packed just now. Try again in a minute.")
                try:
                    (self.folder / "tmp").mkdir(exist_ok=True)
                    folder = Path(tempfile.mkdtemp(prefix="export-", dir=self.folder / "tmp"))
                    home = self.homes.take(home_id)
                    try:
                        export_archive(home.folder, folder / "home.tar.gz")
                    finally:
                        self.homes.leave(home)
                finally:
                    self._packing.release()
            except BaseException as exc:
                self._sent(home_id, folder)
                if isinstance(exc, BackupError):
                    log.error("lastseen: %s couldn't be packed: %s", home_id, exc)
                    raise DomainError(503, "not_packed", "This home couldn't be packed. Whoever runs the server can see why.") from exc
                raise
            return Once(folder / "home.tar.gz", lambda: self._sent(home_id, folder), media_type="application/gzip", filename=f"lastseen-{now():%Y%m%d}.tar.gz")

        @app.post(PAIR, status_code=201)
        def pair(body: PairIn, request: Request):
            slow_down(request)
            if not body.app:
                raise DomainError(409, "sign_in_instead", "In a browser, sign in with your name and password instead.")
            with self._codes_lock:
                home_id, ends = self._codes.get(tidy_code(body.code), ("", 0.0))
            if ends < time.monotonic():
                raise DomainError(403, "bad_code", "That code doesn't work. It may be mistyped, used or over 10 minutes old. Show a new one under Your phone.")
            old = (bearer({b"authorization": request.headers.get("authorization", "").encode()}) or "").partition(".")
            home = self.homes.take(home_id)
            try:
                device, key = home.devices.pair(body.code, body.name, old[2] if old[0] == home_id else None)
                if not self._still_here(home.devices.who(key) or {}):
                    home.devices.remove(device["id"])
                    raise DomainError(403, "bad_code", "That code doesn't work any more.")
            finally:
                self.homes.leave(home)
            with self._codes_lock:
                self._codes.pop(tidy_code(body.code), None)
            return device | {"key": f"{home_id}.{key}"}

        return app


def session_of(headers: dict[bytes, bytes]) -> str | None:
    try:
        morsel = SimpleCookie(headers.get(b"cookie", b"").decode("latin-1")).get(COOKIE)
    except CookieError:
        return None
    return morsel.value if morsel else None


def network_of(scope, headers: dict[bytes, bytes]) -> str:
    """Who to count tries for. The proxy in front adds the caller's address at the end of X-Forwarded-For: only that one is believed, and
    only from a proxy on a private network. An IPv6 caller has a whole /64 to choose from, so that counts as one."""
    peer = (scope.get("client") or ("", 0))[0]
    try:
        address = ipaddress.ip_address(peer)
        if address.is_private or address.is_loopback:
            said = headers.get(b"x-forwarded-for", b"").decode("latin-1").rsplit(",", 1)[-1].strip()
            address = ipaddress.ip_address(said) if said else address
    except ValueError:
        return peer or "unknown"
    return str(ipaddress.ip_network(f"{address}/64", strict=False)) if address.version == 6 else str(address)


def _with_headers(send, more: list[tuple[bytes, bytes]], private: bool):
    async def out(message):
        if message["type"] == "http.response.start":
            headers = list(message.get("headers") or [])
            have = {k.lower() for k, _ in headers}
            headers += [(k, v) for k, v in more if k not in have]
            if private and b"cache-control" not in have:            # a photo says for itself how long it may be kept
                headers.append((b"cache-control", b"no-store"))
            message = {**message, "headers": headers}
        await send(message)
    return out



def _at_most(receive, most: int):
    """A body that doesn't say how long it is stops where it's too long, as if the caller had gone."""
    got = 0

    async def counting():
        nonlocal got
        message = await receive()
        got += len(message.get("body", b""))
        return {"type": "http.disconnect"} if got > most else message
    return counting
