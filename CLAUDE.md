# lastseen

Home object memory: catalogue + places + git-versioned sightings + search + a probabilistic locator,
plus a 2D floor plan, a usage tracker, a wardrobe, checklists, events, a browsable commit history, habits learnt from
history and an assistant pack (one file for a phone's AI chat, and its journal imported back), with a React dashboard.
Specs in `specs/` are the source of requirements (001–006, 014, 016–018, 020, 021, 023, 027–035, 037, 039–041, 043, and 046–067 are built;
015, 019 and 022 were retired by 048; 024–026 are planned, and iteration 6 reserves 036, 038, 042, 044 and 045 with no spec folder
yet: see `docs/roadmap.md`). `docs/architecture.md` explains the modules iteration by iteration; read its "Iteration 5"
section before changing undo, lost mode, loans, bulk add or the web shell, and "Iteration 6, first slice" before changing
patterns, the pack, the journal import or Get started.

## Stack
- Backend: Python 3.12+, FastAPI, SQLite (projection), git CLI (world repo), rapidfuzz, Pillow. Managed with `uv` in `backend/`.
- Web: React 19 + TypeScript + Vite in `web/`. No UI kit: our own components in `web/src/components/ui/` (import from `components/ui.tsx`). Styling in `web/src/styles/` (tokens, base, components, pages, utilities in `@layer`s); every colour is a token defined once with `light-dark()`. Pure helpers in `web/src/lib/` have vitest tests (dev only).
- No UI libraries at all (048 removed three.js with the 3D view and the photo map, ADR-0018). numpy stays for `search.py`.
- Future perception (specs 007–012): Python in `perception/`, PyTorch on Apple MPS. Permissively licensed models only (see `docs/research-notes-perception.md`).

## Commands
- `make install` · `make api` (:8000) · `make web` (:5173, proxies `/api`) · `make build`
- `make test` (pytest, then vitest for `web/src/**/*.test.ts`) · `make typecheck` · `make check` (all + `scripts/check-scenarios.sh`)
- `make export` / `make restore ARCHIVE=… INTO=…`: a self-checked backup (035). Demos and repros use a temp `LASTSEEN_DATA`, never `data/`.
- `make seed` loads the invented sample home (a steady week, spec 047) into an empty `data/`. `make rebuild` rebuilds SQLite from git. `lastseen compact` packs git objects and writes a changed-paths commit-graph (050). `lastseen mcp` runs the stdio MCP server (052). On Windows PowerShell, `./dev.ps1 <command>` wraps dev, build, test, and MCP commands.
- `make context` / `lastseen context` writes `~/LASTSEEN.md` (046); `lastseen journal FILE [--apply]` imports a journal.
  Run them on a temp `LASTSEEN_DATA` for demos; the owner runs them on `data/`.

## Architecture rules
- **One save gate** (055, ADR-0027): a `World` method that saves is marked `@saves` (`savegate.py`), so its reads and checks happen after
  both locks are taken and git is caught up. `repo.transaction()` refuses a commit from outside. Don't take `World._lock` or call
  `sync_if_stale()` in a save, and keep anything slow (network, pictures) out of one.
- **Files outside git** (056, ADR-0028): write photos and settings with `safefile.write_atomic`. Read-change-write of a file in
  `data/config` holds `safefile.settings_lock`, with nothing slow inside it.
- **Slow work is a job** (057, ADR-0029): anything with a network, a whole-repo git command or a clean-up gets a `Kind` in `jobs.py`, never
  a thread or a timer of its own. The API asks with `jobs.ask`, the command line with `jobs.do`. Run git through `WorldRepo.git` or
  `proc.run`, so the job's time limit holds.
- **git first, projection second.** Every write goes through `World` (`backend/lastseen/service.py`): validate → `repo.transaction()` writes files and commits → update `Store`. Never write the SQLite projection without a commit, and never commit without updating the projection.
- The projection must always be rebuildable: `World.rebuild()` must reproduce `Store.snapshot()` exactly (SC-003-05). If you add a table or field, add it to `rebuild()` and `snapshot()`.
- YAML in the world repo: fixed key order (`ITEM_KEYS`), no anchors, one fact per line. JSONL: append-only, sorted keys.
- `locator.py`, `search.py` and `patterns.py` are pure (no I/O). Keep them that way.
- **Retractions, not deletions.** Never remove or rewrite a line in a JSONL log, and never `git revert`. To take a record back, append a retraction next to it through `World.undo_commit`; a loan is closed by appending a close record (`lc_…`). A new undoable verb also gets its `undo <verb>` entry in `KIND_BY_VERB`.
- **A new log dir** goes in `worldrepo.LOG_DIRS` (rebuild, the commit index and undo read it), gets a projection table (bump `SCHEMA_VERSION`), a `_put_*` in `Store.replace_all`, a line in `snapshot()`, a line in `WORLD_README`, and `backup.LOG_DIRS_WITH_PHOTOS` if its records can name a photo. SC-003-05 (rebuild = snapshot) must cover it.
- Undo is append-only (ADR-0013): `World.undo_commit` appends a retraction (`{"id": "x_…", "retracts": …}`) next to every record a commit added and rewrites `last_seen` from the sightings that are left. Every read of sightings, checks, washes and events skips retracted ids (`store._live`); what can be undone is decided in `UndoMixin._undo_problem` only.
- `scans/` in older world repos is the retired photo map's history (048): never write it, never read it in `rebuild()`,
  but keep rendering `scan:` commits and keep their photos in backups.
- Commit messages are structured (ADR-0006): `<verb>: <what>`, a body line per object, and the trailers that `Transaction.full_message()` adds (`Kind`, `Event`, `Undoes`, `Via`, `Items`, then 049's `Places`, `When`, `Routine`, `Returns` from `record_facts`). A new verb needs an entry in `worldrepo.KIND_BY_VERB`. A new fact worth mining goes in `record_facts` (so trailers and the index agree, old commits included), never only in a trailer.
- The commit index is the mining surface (049): `happened_at`, `weekday`, `hour`, `routine`, `returns`, `moves` on every row; `commit_log()` is the export. Read it rather than walking git for analysis.
- An event is one commit (ADR-0007): write it through `_write_sightings(…, event=, extra=)` so the event record, the sightings and every item file land together.
- Never put coordinates, OAuth tokens or raw Google exports in the world repo (ADR-0009). They belong in `data/imports/`, `data/config/` or the OS keychain.
- Assistants and the phone never get destructive actions; their writes go through preview → apply (ADR-0010).
- If you add a projection table or a column (or change an index), bump `store.SCHEMA_VERSION`: an older database is dropped and rebuilt from git once, on start (SC-040-01).
- Error bodies are `{"error": code, "detail": sentence, ...}`. Raise `DomainError` from the service; the API maps it.
- Read-modify-write inside the save gate: whole-list files go through `World._mutate_list` (ids chosen inside it) (SC-040-02/03). Request timestamps go through `util.parse_when(value, field)`.
- Git commands take only validated input (`SAFE_REV`, `SAFE_PATH` in `worldrepo.py`). Never pass request strings straight to git.
- Local only (ADR-0012): `guard.LocalOnly` answers only loopback Hosts plus `LASTSEEN_ALLOWED_HOSTS`, and every write needs the header `X-Lastseen: 1` (`api.ts` sends it; tests use `conftest.app_client`). Never add CORS headers, and any new client (MCP, phone) sends the header (SC-040-18/19).
- Lost mode (033, ADR-0014): a search in progress is only its checks (a `session` key on the check record); a finished search is one `searches/` record, written in the find's commit (`found:`) or as one `searched:` commit. Its order is the locator's, with places ruled out moved last; don't add search maths outside `locator.py`.
- Homes and loans (034, ADR-0015): a person is a place of kind `person`; only a loan puts a thing there (`_sighting_fields`, events and lists refuse one with `use_loans`, pickers leave people out). A loan is a sighting at the person plus a `loans/` record; it's open while no live close record (`closes`) names it, so undoing a return reopens it. `with_person` certainty lives in `service.likely()`, not `locator.py`.
- Bulk add (035): preview → apply, and apply checks every row again (the browser's rows are untrusted); a batch is one `item: add` commit through `_write_sightings(…, new_items=, patches=)`, all or nothing. Undoing an `item: add` archives what it created and takes back the names and tags it merged (`UndoMixin._undo_add`).
- Backups (035, ADR-0016): `backup.py` exports a whitelist (bundle, referenced photos, items.csv, MANIFEST.json) checked from a temporary clone, and never opens `data/` for writing; restore writes only to a new or empty folder and empties it again on any mismatch. Never put `data/config`, `data/imports`, `data/maps` or models in an archive.
- Nightly backup (058, ADR-0030): a setting goes into it only if it can't hold a secret (`nightly.SETTINGS`). A new kind of photo reference
  goes in `backup.referenced_blobs`, and both backups have it. Encrypt only through `crypt.py`. The recovery key is in one answer, the one
  that makes it: never in a log, a status or another file.
- Assistant pack (046, ADR-0019): the pack never holds photos, prices, coordinates, geometry or tokens, and people follow
  the `people` option everywhere (places, loans, the diary). A habit needs `MIN_SUPPORT` cases and states its "n of m".
  The journal speaks the quick log's sentences; an import is preview → apply, one commit per line at its time inside
  `repo.via("journal <hash>")`, and `commits.via` makes a re-import a no-op. Any new client that writes on an assistant's
  behalf gets its own `Via:` value (extend `SAFE_VIA`), never a bypass of the preview.
- Storage compaction & hot cache (050, ADR-0020): `WorldRepo.compact()` runs lossless `repack -A -d` + `commit-graph write --changed-paths` while saves go on (never `-a`: ADR-0029); `WorldCache` (`cache.py`) is strictly in-memory and keyed by `HEAD`, never writing files into `data/` on read.
- Containers, stock & reminders (051, ADR-0021): `is_container`, `container`, and `inventory` are in `OPTIONAL_ITEM_KEYS`. Moving a container writes materialised sightings for its nested non-loaned descendants in one undoable commit; `locator.py` stays untouched (`[HAND]`).
- AI Agent Bridge (052, ADR-0010): `agent_tools.py` + `mcp_server.py` expose read-only tools and two-step `preview_inventory_action` → `apply_inventory_action` writes attributed with `Via: mcp` or `Via: agent`.
- Drawing and templates (041, ADR-0022): `add_places` writes places *with their boxes* in one `place: add …` commit and never
  reuses a name (that's `create_places`, 047). Undoing a `place: add` writes `locations.yaml` without what it made, and
  refuses while anything uses one of them. Drawing maths is pure in `lib/planDraw.ts`; a new template is data in `lib/planTemplates.ts`.
- Drag and the lost layer (043): a drop is an ordinary `placed` sighting. While a thing is held nothing on the page may change
  size (the plan would slide under the finger). Drop targets and counts are pure in `lib/planMove.ts`; `GET /api/plan/lost`
  counts finished, live searches and never feeds the locator.
- Contents report (039, ADR-0023): `report.py` is read only; a past day is the tree at that day's last commit. Money is summed per
  currency, never converted. `purchase.receipt_ref` is a photo: anything that lists blobs in use must count it.
- QR labels (037, ADR-0024): `lib/qr.ts` is ours and pure (no library). A label holds the address from `data/config/labels.json`
  and an id, never contents or a home address. `#/places/<id>` and `#/item/<id>` are printed on stickers: never change them.
- Digital closet (053, ADR-0025): `closet.py` is pure picture maths; `vision.py` is the only module that touches onnxruntime,
  imports it lazily, and must work without the models in `data/models/`. `POST /api/closet/digitise` stores pictures and never
  commits; `add_garments` is one `item: add` commit. Cut-outs are `.webp` blobs named by `wardrobe.picture`: anything that lists
  blobs in use must count them. A tag is made from the id, never stored. Never commit a photo of real clothes.
- The catalog (062, ADR-0034): what's in a collection follows from the category (`catalog.COLLECTIONS`, copied in `mobile/src/core/collections.ts`);
  `collection` on an item only says `desk` or `none`. Ask `closet.picture_of` for the picture to show and `closet.versions_of` for all of them, never
  `wardrobe.picture` yourself. Every thing on a screen is drawn by `ThingPicture`; a new drawing goes in `lib/thingArt.ts`.
- Shop-style pictures (066, ADR-0035): lastseen never calls an AI service; packs are carried by hand. Claude's SVG code is rebuilt from lists in
  `drawings.py`, never passed on as it came. `studio.py` is pure, `studio_packs.py` keeps what went out in
  `data/config/studio.json`. A round always starts from, and is compared with, the original. A result is a proposal until `studio_accept`, and the page never
  says a picture is "the same": the checks can't read lettering. A version's `full` is a blob in use.
- The real product (067, ADR-0038): lastseen opens no shop address and asks no service. A link is stored only through `products.product` and its rules live in three
  places (`products.clean_url`, `lib/product.ts`, `mobile/src/core/product.ts`): change `fixtures/links.json` first. What an AI app or a friend is told comes only from
  `products.about` and `shareText`, never a place, price, note, serial or retailer. An answer is a proposal: nothing ticked, and only empty fields filled.
- Phones (054, ADR-0026): this computer is a loopback `Host` with no forwarding header; every other request to `/api/` needs a paired
  device's key (a browser's cookie, the app's `Authorization: Bearer`) or the API token (`guard.py`), and both stay out of `COMPUTER_WRITES`.
  `By:` for another device is its paired name, never a header it sends (059, ADR-0031). An answer that holds the git remote goes through `sync.masked`.
  A new route that can't be undone or changes where data goes joins `COMPUTER_WRITES`.
  Test clients are local (`app_client`); a phone in a test is another `base_url`. `public/sw.js` never touches `/api/`: keep it so.
- What a phone calls is `phone_api.CALLS` (060, ADR-0032): one commit per call, and an answer only ever gains fields. After changing one, run
  `uv run python -m lastseen.phone_api`. Op ids live in `ops/`, which undo and history leave alone.
- The phone app is `mobile/` (061, ADR-0033). `src/core` has no React Native in it and is tested against the real backend. A change is written to the
  outbox before anything is sent, and its request never changes after the first try. Its colours are `web/src/styles/tokens.css`'s. Packages come in with
  `npx expo install`.
- On a server (065, ADR-0037) each home has its own folder and its own `create_app`. `hosted.Front` decides whose request it is; nothing in a request names
  a home. A new route that touches the server's files, or sends something to an address from a request, goes in `guard.NOT_HOSTED`. In the web
  app, `hosted` (`lib/host.ts`) hides what a server doesn't do.
- A phone may have no computer (064): `state.local`. Never ask for `state.computer` before showing something. Places come from `state.places`,
  not from the copy. A new field on a phone's item means a higher `PHONE_SHAPE` in `changes.py`. Drawings: change `web/src/lib/{colours,garmentArt,thingArt}.ts`
  and copy them to `mobile/src/art/`.
- Every photo field uses `PhotoPick` (camera on a touch screen, choosing everywhere).
- Light by default (053): no blur, transitions or animations (SC-053-15 fails on them), and a new page is loaded with `page(…)` in `App.tsx`.
- On paper: `.no-print` hides, `@media print` is in `utilities.css`.
- Get started (047): `create_places` is one commit and reuses same-named places; the sample is marked by
  `data/config/sample.json`, and `leave_sample()` only ever moves a repo carrying that marker to `data/set-aside/`.

## Workflow rules
- Spec first: add scenarios `### SC-NNN-NN Title` to the spec, then a failing test tagged `@pytest.mark.scenario("SC-NNN-NN")`, then the code. Use commit prefixes `spec(NNN)`, `test(SC-…)`, `feat(SC-…)`.
- UI-only scenarios may be tagged `(manual)` until Playwright tests exist. Web tests put the id in a string (`const SCENARIO = "SC-027-01"`) so `check-scenarios.sh` finds it.
- A query param that only opens or closes something on a page (the map's `?place=`) goes in `SOFT_PARAMS` (`lib/route.ts`): changing it doesn't remount the page, and `pushParam` gives it a Back step (spec 031).
- **Use the shared components** (ADR-0017): import from `components/ui.tsx` (`Button`, `Chip`, `Card`, `Dialog`/`Sheet`/`PromptDialog`/`ConfirmDialog`, `Tabs`/`Segmented`, `Combobox`, `Menu`, `InlineText`, `Async`, `EmptyState`/`ErrorState`, `Skeleton`, `Icon`), and `PlacePicker`/`ItemPicker` for choosing a place or a thing. Don't hand-roll a button, modal, picker or toast, and don't add a UI library. Pure logic goes in `web/src/lib/` with a vitest test.
- UI: no raw colours outside `tokens.css` (use the scales for type, space and radius); touch targets 44 px under `(pointer: coarse)`; a write calls `changed(message, {scopes, undo})`, a failure `fail(e, retry)` (a read's scopes cover everything it shows, counts included: place and category counts change when items move); no `window.prompt`/`confirm` (use `PromptDialog`/`ConfirmDialog`); data goes through `<Async>` or shows its error.
- Tests use real git and real SQLite in temp dirs (see `tests/conftest.py`). No mocks of the world repo.
- **Never commit `data/`, real photos of a home, or anything personal.** Screenshots only show the sample home.
- Learner-owned code: `backend/lastseen/locator.py` is the owner's exercise to rewrite (spec 010). Don't rewrite it unless asked. Propose changes as a diff with reasoning. Tasks tagged [HAND] in `specs/*/tasks.md` are the owner's too.
- Record non-obvious decisions as ADRs in `docs/adr/` (context, options, decision, consequences, revisit-when). The next free number is 0039; 0008 is reserved for merging duplicates (PROMPTS.md §3). Check the folder before naming one in a plan: the iteration-5 drafts guessed numbers that were taken.
- Finishing a spec: set its status line to done, record anything that differs from the plan under "Deviations" in its plan.md, add its row to `specs/README.md` and `docs/roadmap.md` (the README only when the feature changes what lastseen is; its demo is `scripts/demo_video.py`), its modules, data and verbs to `docs/architecture.md`, and any new rule here. Run the full `uv run pytest -q`, `npx tsc -b && npm run build` in `web/`, and `scripts/check-scenarios.sh`.
