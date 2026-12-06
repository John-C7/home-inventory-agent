# 026 plan (phase 7)

| Piece | Where (planned) |
|---|---|
| MCP server (stdio) over the local HTTP API | `backend/lastseen/mcp_server.py`, entry point `lastseen-mcp`; the official Python MCP SDK, pinned to a version that speaks spec 2026-07-28 |
| Preview tokens | `quick.py` gains a signed, expiring token (HMAC with a per-install secret in `data/config/`) |
| `Via:` trailer + index column | `worldrepo.Transaction.via`, `store.commits.via` (bump `SCHEMA_VERSION`) |
| Device pairing + auth middleware for non-loopback requests | `backend/lastseen/devices.py`, `api.py` middleware |
| PWA | `web/public/manifest.webmanifest`, a small service worker (shell only), `pages/Go.tsx`, an IndexedDB outbox |

Order: `Via:` (SC-026-05) → preview tokens → MCP read tools → MCP apply (SC-026-01..03) → pairing and auth (SC-026-04) → `#/go` + PWA (SC-026-06) → the client checks (SC-026-07).
