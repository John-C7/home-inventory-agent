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

A pure ASGI middleware, so uploads stream through untouched and nothing is read before the checks.
"""
from __future__ import annotations

import hmac
import json
import os
from collections.abc import Iterable
from urllib.parse import urlsplit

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
UNAUTHORIZED = {"error": "unauthorized",
                "detail": f"Valid Authorization: Bearer <token> header required ({TOKEN_ENV} is enabled)."}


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
        "household_actor_headers": ["X-Lastseen-Actor", "Tailscale-User-Name", "Tailscale-User-Login"],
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


class LocalOnly:
    def __init__(self, app, allowed_hosts: Iterable[str] | None = None, api_token: str | None = None):
        self.app = app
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
        auth = headers.get(b"authorization", b"").decode("latin-1").strip()
        bearer_ok = False
        if self.api_token and auth.lower().startswith("bearer "):
            presented = auth[7:].strip()
            bearer_ok = hmac.compare_digest(presented, self.api_token)
        # If LASTSEEN_API_TOKEN is set and the request comes over a non-loopback host to any /api/* route
        # other than /api/health, require a valid bearer token (spec 026).
        path = scope.get("path", "")
        if (self.api_token and host_name not in LOOPBACK
                and path.startswith("/api/") and path != "/api/health" and not bearer_ok):
            return await _refuse(send, 401, UNAUTHORIZED)
        if scope["type"] == "http" and scope.get("method", "GET").upper() not in SAFE_METHODS:
            origin = headers.get(b"origin")
            if bearer_ok:
                return await self.app(scope, receive, send)
            if (headers.get(HEADER, b"").strip() != b"1"
                    or headers.get(b"sec-fetch-site", b"").lower() == b"cross-site"
                    or (origin is not None and not origin_allowed(origin.decode("latin-1").strip(), host))):
                return await _refuse(send, 403, FORBIDDEN)
        return await self.app(scope, receive, send)


async def _refuse(send, status: int, body: dict) -> None:
    data = json.dumps(body).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode()),
                            (b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": data})
