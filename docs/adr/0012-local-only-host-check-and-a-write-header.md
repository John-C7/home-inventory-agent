# ADR-0012: Answer only local names, and require a custom header on every write

**Status:** accepted · **Date:** 2026-10-01

## Context
lastseen has no login yet (013 is planned). It listens on 127.0.0.1, which keeps other computers out but
not other web pages open in your own browser (B-11, spec 040):
- **Cross-site writes.** Any site can send a POST to `http://127.0.0.1:8000` without asking, as long as it's
  a "simple" request: no body, a form body or a multipart upload. Running a routine
  (`POST /api/routines/gym/run`) or uploading a photo needs nothing more.
- **DNS rebinding.** A site can point its own name at 127.0.0.1 after the page has loaded. Its scripts
  then read `/api/items` as "same origin", and the whole inventory leaves the machine. The browser still
  sends `Host: attacker.example`.

## Options
1. **CSRF tokens** (a cookie or a token embedded in the page). This needs a session and a token in every
   form; the CLI, tests and the future MCP server would need to fetch one first.
2. **Check `Origin` only.** Browsers send `Origin` on cross-site POSTs, but not always on same-site ones,
   older clients may leave it out, and it does nothing against DNS rebinding.
3. **A Host allow-list plus a required custom header on writes.** A page can't add a custom header to a
   cross-origin request without a CORS preflight, and lastseen never answers one (it sends no CORS
   headers). Non-browser clients (curl, the CLI, MCP) just send the header. Unknown `Host` names are
   refused, which stops DNS rebinding for reads and writes alike.

## Decision
Option 3, with `Origin` and `Sec-Fetch-Site` as a second check:
- `guard.LocalOnly` is a pure ASGI middleware in front of the whole app (API and dashboard).
- **Host:** `127.0.0.1`, `localhost` and `[::1]` on any port are allowed, plus the names in
  `LASTSEEN_ALLOWED_HOSTS` (comma-separated; `*.ts.net` allows every name under `ts.net`). Anything else
  gets `400 bad_host`.
- **Writes** (any method except GET, HEAD and OPTIONS) need `X-Lastseen: 1`. An `Origin`, when sent, must
  name the request's own host; two loopback names count as the same host, because the Vite dev server on
  :5173 forwards to :8000. `Sec-Fetch-Site: cross-site` is refused. Otherwise the answer is
  `403 forbidden_origin`.
- The dashboard's `api.ts` sends the header on every request. The tests allow `testserver` through the
  environment variable and send the header from `conftest.app_client`.

## Consequences
- A script that writes must add `-H 'X-Lastseen: 1'`. Reads need nothing.
- A browser tab opened before the upgrade runs the old bundle, so its writes get 403 until it is reloaded.
  The error says so.
- Reaching lastseen by a LAN IP or a hostname needs that name in `LASTSEEN_ALLOWED_HOSTS`. 026 adds the
  tailnet name this way.
- This is not authentication. Anything that can open a TCP connection to 127.0.0.1 can still read and
  write, which is the same trust model as before.

## Revisit when
- 013 (gatehouse login) or 026 (device tokens) adds real authentication: the header stays as a CSRF guard,
  and the Host list may move to configuration.
- lastseen binds to anything other than loopback.
