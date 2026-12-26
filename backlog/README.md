# Backlog — Bugs, UI Polish & Usability Improvements

This folder tracks the next batch of bug fixes, UI improvements, usability enhancements, and deferred P2 features for **home-inventory-agent** (`lastseen`), organized into three parallel, conflict-free tracks.

## Workflow
1. **Spec:** Three Helium spec-writer subagents write detailed engineering specs in `backlog/specs/`.
2. **Implement:** Three fresh Helium implementer subagents build each spec in isolated git worktrees (`feat/backlog-backend`, `feat/backlog-core-ux`, `feat/backlog-settings-history-ui`).
3. **Review:** Three read-only Helium reviewer subagents audit each branch's diff against its spec, cross-track API contracts, security/privacy invariants, and UI rules.
4. **Merge & Verify:** Findings are resolved, branches are merged into `main`, worktrees are removed, full verification runs (`pytest`, `vitest`, `tsc`, `vite build`, `check_scenarios.py`, Playwright E2E), and `main` is pushed to `origin` (`https://github.com/John-C7/home-inventory-agent.git`).

---

## Backlog Items

| ID | Category | Priority | Track | Title | Status |
|---|---|---|---|---|---|
| **B-001** | Bug Fix | P0 | 1 (Backend) | History `via` exact/prefix matching (`mcp`/`agent`/`any`), `by` actor filter, and `snapshot()` parity | done (`d0f1a1f`) |
| **B-002** | Feature / Usability | P1 | 1 (Backend) | Per-kind reminder opt-out (`muted_kinds`), per-item snoozing (`POST /api/reminders/snooze`), and `location_id`/`location_phrase` on `checkup_due` | done (`d0f1a1f`) |
| **B-003** | Feature / Security | P1 | 1 (Backend) | Passphrase-encrypted `.bundle.enc` download endpoint (`POST /api/storage/sync/encrypted-bundle`) with zero writes in `data/` | done (`d0f1a1f`) |
| **B-004** | UI / Data | P2 | 1 + 3 | Expose container & inventory metadata in `place_view()` and render badges in `PlaceView.tsx` | done (`d0f1a1f`, `5b327af`) |
| **B-005** | Bug Fix | P0 | 2 (Core UX) | Fix `Organise.tsx` `total()` double-counting deduplicated `checkup_due`/`stale` items + add 1-click "Still there" & "Snooze 7d" on RemindersPanel | done (`fe097e8`) |
| **B-006** | Bug Fix | P0 | 2 (Core UX) | Fix `QuickLog.tsx` & `Dialogs.tsx` (`LogSightingDialog`) to render `preview.container` chip and use safe container reversal Undo | done (`fe097e8`) |
| **B-007** | Bug Fix / Usability | P0 | 2 (Core UX) | Fix `Items.tsx` `Hot / Frequent` filter to respect category/place/archived filters, avoid loading flash, fix count, prune hidden `selected` IDs, and add bulk "Pack into container" with safe Undo | done (`fe097e8`) |
| **B-008** | Bug Fix | P1 | 2 (Core UX) | Lock `ItemPage.tsx` stock/check-up/condition inputs when `it.archived` is true, and exclude descendant containers from container dropdown | done (`fe097e8`) |
| **B-009** | Bug Fix / Safety | P0 | 3 (Settings & History UI) | Fix `Settings.tsx` "Send now" disabled state when `webhookDirty`, wrap destructive "Delete orphan blobs" & "Bundle & squash history" in `ConfirmDialog`, and guard `navigator.clipboard?.writeText` in `Settings.tsx` & `Assistant.tsx` | done (`5b327af`) |
| **B-010** | Feature / Usability | P1 | 3 (Settings & History UI) | Settings upgrades: per-kind reminder toggles + snooze list/clear, encrypted `.bundle.enc` download form, household actor quick-pick chips from `Places → People` (+ active actor badge in `SettingsPopover.tsx`), and user-confirmed 1-click Calendar/Timeline suggestion actions | done (`5b327af`) |
| **B-011** | UI / Usability | P1 | 3 (Settings & History UI) | History assistant source filter (`Any source` / `Any assistant` / `Journal` / `MCP` / `HTTP Agent`), `By: <actor>` trailer chips & actor filter, differentiated `Via:` labels (`from MCP`, `from AI agent`, `from journal`), and `Assistant.tsx` origin-aware HTTP endpoint URL | done (`5b327af`) |
| **B-012** | Feature | Later | – | **Last seen mobile app.** Comes after the backend work: changes 1 to 6 in [the design note](../diagrams/design-note.md#the-changes-in-order), with 5 (a key per device) and 6 (safe retries and sync) required. Decide then between an installable web app (planned in [spec 026](../specs/026-phone-and-assistants/spec.md)) and a native one (a non-goal there today) | later |

---

## Specs

- [001-history-reminders-sync-backend.md](specs/001-history-reminders-sync-backend.md) — Track 1: Backend (B-001, B-002, B-003, B-004 backend) — **Status:** `done` (`d0f1a1f`, merged `358b80e`)
- [002-quicklog-items-organise-ux.md](specs/002-quicklog-items-organise-ux.md) — Track 2: Core UX (B-005, B-006, B-007, B-008) — **Status:** `done` (`fe097e8`, merged `5e6c25e`)
- [003-settings-history-assistant-ui.md](specs/003-settings-history-assistant-ui.md) — Track 3: Settings, History, Assistant & PlaceView UI (B-009, B-010, B-011, B-004 frontend) — **Status:** `done` (`5b327af`, merged `6bf373d`)

---

## Shared API & Type Contract

All three tracks strictly share this contract (types pre-added to `web/src/types.ts` on `main`):

1. **History commit filtering (`GET /api/commits`):**
   - Query param `via`: accepts `"any"` (any non-null, non-empty `via`), `"journal"`, `"mcp"`, `"agent"`.
   - SQL in `Store.commits()`:
     - `via == "any"`: `AND via IS NOT NULL AND via != ''`
     - otherwise: `AND (via = ? OR via LIKE ?)` with `(via, f"{via} %")`.
   - Optional query param `by: str | None = None`: matches `AND by_actor = ?` (validated trimmed string ≤ 64 chars matching `SAFE_BY`).
   - `Store.snapshot()` commits tuple appends `c["by"]`.
   - `CommitRow.by?: string | null`.

2. **Reminder preferences & snooze (`reminders.py`, `inventory.py`, `api.py`):**
   - `REMINDER_KINDS = ("overdue_loan", "low_stock", "checkup_due", "out_of_place", "warranty_expiring")`.
   - `data/config/reminders.json` gains optional fields (defaulted in `default_config()`):
     - `muted_kinds: list[str]` (default `[]`, subset of `REMINDER_KINDS`)
     - `snoozed: dict[str, str]` (default `{}`, `"<kind>:<item_id>"` → UTC ISO expiry timestamp)
   - `public_config()` returns active (non-expired) `snoozed` dict and `muted_kinds` list (pure read; never writes on GET).
   - `PATCH /api/reminders/config` accepts optional `muted_kinds: list[str] | None = None` (prunes expired snoozes on write).
   - New `POST /api/reminders/snooze`:
     - Body: `{ kind: str, item_id: str, hours?: int (default 168, 1..2160), clear?: bool (default false) }`.
     - Validates `kind in REMINDER_KINDS` and non-empty `item_id`. Sets or clears `"<kind>:<item_id>"` (pruning expired entries), returns `public_config(cfg)`.
   - `world.reminders(at=None, include_muted: bool = False)` and `GET /api/reminders?include_hidden=0`:
     - `checkup_due` items include optional `location_id: str | None` and `location_phrase: str | None`.
     - Filters out reminders where `kind in cfg["muted_kinds"]` or `f"{kind}:{item_id}"` has an unexpired snooze relative to `at or now()`. Returns `hidden_count: int` when muted/snoozed items were filtered.
     - `build_digest()` uses the same filtered `world.reminders(at=at)`.
   - `ReminderConfig`: `muted_kinds?: string[]; snoozed?: Record<string, string>;`.
   - `ReminderItem`: `location_id?: string | null; location_phrase?: string | null;`.
   - `RemindersResponse`: `hidden_count?: number;`.

3. **Encrypted backup bundle API (`sync.py`, `api.py`):**
   - `build_encrypted_bundle_bytes(world, passphrase: str) -> bytes`: validates passphrase length ≥ 8 chars (`422 validation_error`), bundles into a `TemporaryDirectory`, encrypts with `encrypt_bytes()`, returns raw bytes (zero writes into `data/`).
   - `POST /api/storage/sync/encrypted-bundle`:
     - Body: `{ passphrase: str }` (min length 8, max length 256).
     - Returns `application/octet-stream` with `Content-Disposition: attachment; filename="lastseen-world-YYYYMMDD.bundle.enc"` and `Cache-Control: no-store`.
     - Raises `409 empty_world` if repo has no commits. Passphrase is never stored or logged.

4. **PlaceView inventory metadata (`placeview.py`):**
   - `row(d)` adds `is_container: bool`, `contents_count: int`, `container: str | None`, `inventory: dict | None`.
   - `PlaceItem`: `is_container?: boolean; contents_count?: number; container?: string | null; inventory?: InventoryInfo | null;`.

5. **QuickLog container type:**
   - `QuickResult`: `container?: { id: string; name: string; score?: number } | null;`.

---

## Hard Invariants
- **Never modify `backend/lastseen/locator.py`** (`[HAND]` learner-owned).
- **Never commit:** `data/`, `LASTSEEN.md`, `backend/.venv/`, `web/node_modules/`, `web/dist/`, `web/test-results/`, `web/playwright-report/`.
- **Git first, SQLite projection second:** `World.rebuild()` reproduces `Store.snapshot()` exactly (`SC-003-05`).
- **Read-only GETs & exports:** Never write into `data/` on GET requests or exports (`SC-035-09`).
- **Keep `bulk.py` `EXPORT_COLUMNS` unchanged** (`SC-035-08`).
- **UI rules:** Shared components from `web/src/components/ui.tsx`, no raw colors outside `tokens.css`, no `window.prompt`/`window.confirm`, pure helpers in `web/src/lib/` with Vitest tests.
