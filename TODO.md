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
- [x] **Interactive plan drawing & templates (Spec 041):** Rubber-band room and furniture drawing, wall snapping with a size badge, furniture/room/home templates in one undoable commit.
- [x] **Plan drag-and-drop & heat layer (Spec 043):** Drag items between places directly on the 2D plan, and a "where things get lost" heat layer from `searches/` history.
- [x] **Contents report & QR labels (Specs 039, 037):** A printable report of what you own and paid, as of any day; QR stickers for boxes and places.
- [x] **lastseen on your phone (Spec 054):** Pairing with a one-time code, an installable app with an offline shell, and camera buttons.
- [ ] **Set it up on your own phone** (054 T4), before printing labels.
- [ ] **Print one sheet of labels and scan it with your phone** (037 T7).
- [ ] **Future graphics pass:** Any additional 2D/visual polish after core inventory and agent workflows are complete.

---

## 4. Helium Audit Improvements (Completed P0 / P1)
- [x] **Settings / Data & Backup page (`#/settings`):** Consolidated Storage & Cache (`compact`, `cache/warm`, `cache/save`, `blobs/prune` scan + apply, `archive`), Private Backup Sync (`confirm_private` guard + push), Proactive Reminders (masked `webhook_url` / `webhook_configured` handling, preview/dispatch, delivery history), Calendar & Timeline integrations (`.ics` export + read-only `.ics`/JSON packing & visit suggestions), and Remote Access / Household Actor (`X-Lastseen-Actor` saved in `localStorage` and sent on write requests).
- [x] **Web UX polish:** Slimmed `#/assistant` to focus on MCP / `LASTSEEN.md` / Journal import with a link to `#/settings`; deduplicated critical `checkup_due` items between Reminders and Stale queues on Organise and included reminders in the tidy count; added `overdue_loan` return & open actions and `warranty_expiring` open actions; added `purchase.date` + Enter-to-save on ItemPage blur inputs; wired undo toasts for stock adjustments and container pack/remove (using safe reversal writes so Undo never fails on catalogue commits); added copyable Restock list on Items; deduplicated recent vs. hot chips on Find.
- [x] **Backend storage & agent/MCP hardening:** Coordinated P0/P1 audit work on parallel feature branches (webhook masking & auth hardening, storage/cache reliability, MCP/agent verification).

---

## 5. Remaining Future Ideas (P2)
- [x] **Encrypted cloud backup UI:** Exposed passphrase-encrypted `.bundle.enc` download (`POST /api/storage/sync/encrypted-bundle`) from `#/settings` alongside CLI sync.
- [x] **Calendar / Timeline one-click actions:** Turned matched packing lists, routines, and Timeline visit suggestions into pre-filled `RunSheet` / `LogSightingDialog` / `#/lists` actions (strictly user-confirmed).
- [x] **Notification preferences per reminder kind:** Added per-kind opt-out (`muted_kinds`) and per-item snoozing (`POST /api/reminders/snooze`, Organise `"Snooze 7d"` with Undo, and Settings snooze management).
- [x] **Multi-household member picker:** Added preset household actor quick-pick chips synced from `Places → People` in `#/settings` plus active actor badge in `SettingsPopover`.
