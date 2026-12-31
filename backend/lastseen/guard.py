"""Local-only access (spec 040, B-11, ADR-0012).

lastseen listens on 127.0.0.1 and has no login yet (013), so two things must not work:

- **DNS rebinding.** A page on attacker.example re-points its own name at 127.0.0.1 and then reads
  /api/items as "same origin". The browser still sends `Host: attacker.example`, so every request
  whose Host isn't one of this computer's own names (or a name the owner allowed) is refused.
- **Cross-site writes.** A page on any site may send a body-less POST or a multipart upload to
  127.0.0.1 without asking (a "simple" request). A custom header can't be sent cross-site without a
  CORS preflight, and lastseen never answers one, so every write must carry `X-Lastseen: 1`. As a
  second check, a write whose `Origin` is another host, or whose `Sec-Fetch-Site` is `cross-site`, is
  refused even with the header.

Any device but this computer also needs to be paired (spec 054, ADR-0026) or to send the API token. What it changes is signed with the
name its key was given, not with a name it claims, and the computer's own controls stay out of reach of both (spec 059). "This computer" is a loopback
name with no sign of a proxy: `tailscale serve` passes requests on from other devices, whatever name they claim.

A pure ASGI middleware, so uploads stream through untouched and nothing is read before the checks.
"""
from __future__ import annotations

import hmac
import json
import os
from collections.abc import Callable, Iterable
from http.cookies import CookieError, SimpleCookie
from urllib.parse import urlsplit

from .devices import API_TOKEN_NAME, COOKIE

LOOPBACK = ("127.0.0.1", "localhost", "::1")
ENV = "LASTSEEN_ALLOWED_HOSTS"
TOKEN_ENV = "LASTSEEN_API_TOKEN"
HEADER = b"x-lastseen"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

BAD_HOST = {"error": "bad_host",
            "detail": "lastseen only answers on this computer (127.0.0.1 or localhost). To reach it by "
                      f"another name, add that name to {ENV} and restart lastseen."}
# "reload the page": a tab opened before an upgrade runs a dashboard that doesn't send the header yet.
FORBIDDEN = {"error": "forbidden_origin",
             "detail": "Changes have to come from the lastseen app. If you are in it, reload the page."}
NOT_PAIRED = {"error": "not_paired",
              "detail": "This device isn't paired with lastseen. On your computer, open More, then Your phone, and show a code."}
COMPUTER_ONLY = {"error": "computer_only", "detail": "That's done on the computer lastseen runs on, not from a phone."}

FORWARDED = (b"forwarded", b"x-forwarded-for", b"x-forwarded-host", b"x-forwarded-proto", b"x-real-ip")
PAIR = "/api/devices/pair"
DEVICES = "/api/devices"
# What can't be undone or changes where data goes. Reads under these stay open to a paired phone, but not the list of phones.
COMPUTER_WRITES = ("/api/admin/", "/api/storage/", "/api/setup/leave-sample", "/api/reminders/config", "/api/reminders/dispatch",
                   "/api/labels/base", "/api/backup")


# A home on a server (spec 065). These work on the server's own files, or have it send something to an address you give.
HOME_SCOPE = "lastseen_home"
NOT_HOSTED = ("/api/admin/", "/api/storage/", "/api/backup", "/api/system/", "/api/context/setup", "/api/setup/leave-sample",
              "/api/reminders/dispatch")
NOT_HOSTED_WRITES = ("/api/reminders/config", "/api/labels/base")
SIGNED_OUT = {"error": "signed_out", "detail": "Sign in first."}
NOT_ON_A_SERVER = {"error": "not_hosted", "detail": "That works on the computer lastseen runs on. This one is run for you."}
SIGN_IN_FOR_THAT = {"error": "computer_only", "detail": "Sign in to lastseen in a browser for that."}


def is_remote(host_name: str, headers: dict[bytes, bytes]) -> bool:
    return host_name not in LOOPBACK or any(k in FORWARDED or k.startswith(b"tailscale-") for k in headers)


def device_key(headers: dict[bytes, bytes]) -> str | None:
    """A browser keeps its key in a cookie. The phone app sends it in a header (spec 059)."""
    if (key := bearer(headers)) is not None:
        return key
    try:
        morsel = SimpleCookie(headers.get(b"cookie", b"").decode("latin-1")).get(COOKIE)
    except CookieError:
        return None
    return morsel.value if morsel else None


def bearer(headers: dict[bytes, bytes]) -> str | None:
    auth = headers.get(b"authorization", b"").decode("latin-1").strip()
    return auth[7:].strip() if auth.lower().startswith("bearer ") else None


def api_token_from_env(value: str | None = None) -> str | None:
    raw = os.environ.get(TOKEN_ENV, "") if value is None else value
    tok = raw.strip()
    return tok or None


def access_status(allowed_hosts: Iterable[str] | None = None, port: int = 8000) -> dict:
    """Report Tailnet / remote access configuration & copy-paste setup commands (spec 026)."""
    extra = list(allowed_from_env() if allowed_hosts is None else allowed_hosts)
    token_set = bool(api_token_from_env())
    return {
        "loopback": list(LOOPBACK),
        "allowed_hosts": extra,
        "remote_enabled": bool(extra),
        "api_token_configured": token_set,
        "pwa_manifest": "/manifest.webmanifest",
        "tailscale_commands": {
            "serve": f"tailscale serve --bg http://127.0.0.1:{port}",
            "env_unix": f'LASTSEEN_ALLOWED_HOSTS="*.ts.net" lastseen serve --port {port}',
            "env_powershell": f'$env:LASTSEEN_ALLOWED_HOSTS="*.ts.net"; lastseen serve --port {port}',
        },
        "household_actor_headers": ["X-Lastseen-Actor"],
    }


def allowed_from_env(value: str | None = None) -> tuple[str, ...]:
    """`LASTSEEN_ALLOWED_HOSTS="mac.tail1234.ts.net, *.home.example"` → lower-case names."""
    raw = os.environ.get(ENV, "") if value is None else value
    return tuple(h.strip().lower().rstrip(".") for h in raw.split(",") if h.strip())


def split_host(host: str) -> tuple[str, str | None]:
    """"[::1]:8000" → ("::1", "8000"); "Localhost" → ("localhost", None)."""
    host = host.strip().lower()
    if host.startswith("["):
        end = host.find("]")
        if end < 0:
            return "", None
        name, rest = host[1:end], host[end + 1:]
        return name, rest[1:] if rest.startswith(":") and rest[1:] else None
    name, sep, port = host.partition(":")
    return name.rstrip("."), port if sep and port else None


def name_allowed(name: str, extra: Iterable[str]) -> bool:
    if not name:
        return False
    if name in LOOPBACK:
        return True
    for pattern in extra:
        if pattern.startswith("*."):
            if name.endswith(pattern[1:]):         # "*.ts.net": any name under ts.net, not ts.net itself
                return True
        elif name == pattern:
            return True
    return False


def origin_allowed(origin: str, host: str) -> bool:
    """The page that sent the write must be served from the host it writes to. Two loopback names
    count as one (the Vite dev server on :5173 forwards /api to :8000)."""
    if origin == "null":
        return False
    try:
        parts = urlsplit(origin)
        o_name, o_port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not o_name:
        return False
    h_name, h_port = split_host(host)
    if o_name in LOOPBACK and h_name in LOOPBACK:
        return True
    if o_name != h_name:
        return False
    if h_port is None or o_port is None:          # behind a TLS proxy the Host often has no port
        return True
    return str(o_port) == h_port


def foreign_write(headers: dict[bytes, bytes], host: str) -> bool:
    """A change that another site may have sent: without the app's header, or from a page that isn't served from here."""
    origin = headers.get(b"origin")
    return (headers.get(HEADER, b"").strip() != b"1" or headers.get(b"sec-fetch-site", b"").lower() == b"cross-site"
            or (origin is not None and not origin_allowed(origin.decode("latin-1").strip(), host)))


class HomeOnly:
    """In front of one home on a server with several (spec 065). `hosted.Front` has settled who is asking and which home is theirs, and
    says so in the scope, where no request can write. Here is what can't be done on someone else's computer."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        who = scope.get(HOME_SCOPE)
        if who is None:
            return await _refuse(send, 401, SIGNED_OUT)
        path, reads = scope.get("path", ""), scope.get("method", "GET").upper() in SAFE_METHODS
        if path.startswith(NOT_HOSTED) or (not reads and path.startswith(NOT_HOSTED_WRITES)):
            return await _refuse(send, 403, NOT_ON_A_SERVER)
        if who["device"] and (path == DEVICES or path.startswith(DEVICES + "/")
                              or (scope.get("method") == "DELETE" and "/pictures/" in path)):
            return await _refuse(send, 403, SIGN_IN_FOR_THAT)
        scope["lastseen_remote"], scope["lastseen_by"] = True, who["name"]
        return await self.app(scope, receive, send)


class LocalOnly:
    def __init__(self, app, allowed_hosts: Iterable[str] | None = None, api_token: str | None = None,
                 who: Callable[[str | None], dict | None] = lambda _key: None):
        self.app = app
        self.who = who
        self.extra = allowed_from_env(None if allowed_hosts is None else ",".join(allowed_hosts))
        self.api_token = api_token_from_env(api_token)

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = {k.lower(): v for k, v in scope.get("headers") or []}
        host = headers.get(b"host", b"").decode("latin-1")
        host_name = split_host(host)[0]
        if not name_allowed(host_name, self.extra):
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1008})
            return await _refuse(send, 400, BAD_HOST)
        presented = bearer(headers)
        bearer_ok = bool(self.api_token and presented) and hmac.compare_digest(presented.encode(), self.api_token.encode())
        path = scope.get("path", "")
        remote = scope["lastseen_remote"] = is_remote(host_name, headers)
        reads = scope.get("method", "GET").upper() in SAFE_METHODS
        if remote and path.startswith("/api/") and path not in ("/api/health", PAIR):
            device = None if bearer_ok else self.who(device_key(headers))
            if not bearer_ok and device is None:
                return await _refuse(send, 401, NOT_PAIRED)
            scope["lastseen_by"] = device["name"] if device else API_TOKEN_NAME      # who changes something, by its key
            if path == DEVICES or path.startswith(DEVICES + "/"):
                return await _refuse(send, 403, COMPUTER_ONLY)
            forgets_picture = scope.get("method") == "DELETE" and "/pictures/" in path      # its file can go for good (spec 062)
            if not reads and (path.startswith(COMPUTER_WRITES) or forgets_picture):
                return await _refuse(send, 403, COMPUTER_ONLY)
        if scope["type"] == "http" and scope.get("method", "GET").upper() not in SAFE_METHODS:
            if bearer_ok:
                return await self.app(scope, receive, send)
            if foreign_write(headers, host):
                return await _refuse(send, 403, FORBIDDEN)
        return await self.app(scope, receive, send)


async def _refuse(send, status: int, body: dict) -> None:
    data = json.dumps(body).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode()),
                            (b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": data})
