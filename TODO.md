# TODO — Next Improvements

Follow-up items for **home-inventory-agent** (`lastseen`), covering git storage/caching, personal AI agent integration, and deferred visual work.

---

## 1. Space-Efficient Git Logs & Fast State / Hot-Item Caching
- [x] **Persistent cache warm-up across restarts:** Persist `WorldCache` LFU hot-item and query frequency counters to `data/config/cache-stats.json` (excluded from exports, never written on read-only calls) and automatically warm core state + top queries on server boot (`POST /api/storage/cache/save`, `POST /api/storage/cache/warm`).
- [x] **Long-term archive / snapshot pruning:** Added lossless history bundling + optional single-commit snapshot squashing (`POST /api/storage/archive`, `lastseen archive [--squash]`) that preserves `World.rebuild() == Store.snapshot()`, plus orphan photo blob pruning (`POST /api/storage/blobs/prune`, `lastseen prune-blobs [--apply]`).
- [x] **Automated private remote backup sync:** Added opt-in private remote git sync (`backend/lastseen/sync.py`, `GET/POST /api/storage/sync*`, `lastseen sync configure|push|status`) with public-host safety guard and passphrase-encrypted `.bundle.enc` support.

---

## 2. Personal AI Agent Integration (Organize, Remind, Locate)
- [x] **Proactive reminders & scheduled nudges:** Added deduplicated reminder digest evaluation, webhook delivery, optional background scheduler, and cron-ready CLI (`backend/lastseen/reminders.py`, `/api/reminders/config`, `/api/reminders/dispatch`, `lastseen remind --dispatch`).
- [x] **Calendar & Timeline integration (Specs 024 / 025):** Added Google Maps Timeline visit suggestions (`/api/integrations/timeline/suggest`), subscribable RFC 5545 `.ics` feed (`/api/integrations/calendar.ics`, `lastseen calendar`), and `.ics`/JSON packing-nudge suggestions (`/api/integrations/calendar/suggest`) — all user-confirmed, never auto-applied.
- [x] **Tailnet PWA & remote access (Specs 026 / 013):** Added PWA manifest (`web/public/manifest.webmanifest`), `/api/system/access` & `lastseen tailscale` setup helper, optional `LASTSEEN_API_TOKEN` bearer auth for remote `/api/agent/*` clients, and multi-person household `By:` commit trailers (`X-Lastseen-Actor`, `Tailscale-User-Name`, `Tailscale-User-Login`).
- [x] **End-to-end client & UI verification:**
  - [x] Verified `lastseen mcp` (`lastseen-mcp`) end-to-end over live stdio subprocess pipes (`test_mcp_stdio_live_subprocess_roundtrip`) and documented client configs in [docs/mcp-clients.md](docs/mcp-clients.md) for Claude Desktop, Cursor, and Gemini CLI.
  - [x] Added Playwright E2E test suite (`web/e2e/inventory.spec.ts`, `npm run test:e2e`) covering Containers, Stock, Reminders, Storage compaction, and the Assistant MCP preview/apply flow.

---

## 3. Visuals & Graphics *(Deferred)*
- [ ] **Interactive plan drawing & templates (Spec 041):** Rubber-band room drawing, wall snapping, and furniture/home templates.
- [ ] **Plan drag-and-drop & heat layer (Spec 043):** Drag items between places directly on the 2D plan and visualize a "where things get lost" heat layer from `searches/` history.
- [ ] **Future graphics pass:** Any additional 2D/visual polish after core inventory and agent workflows are complete.
