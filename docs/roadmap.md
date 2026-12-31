# lastseen roadmap

A **phase** is a product step; an **iteration** is one build sitting. Iteration 5 filled in between phases 4 and 6,
and iteration 6 (specs 036–039, 041+) can run alongside phases 6–7, because a few of its specs wait for 026.

| Phase | Specs | What | Status |
|---|---|---|---|
| 1 | 001–006 | Catalogue, places, git history, search, locator v1, dashboard | ✅ built |
| 2 | 014–018 | Floor plan + 3D, photo map, usage tracker, wardrobe, checklists | ✅ built |
| 3 | 019–021 | Map quality, readable commit history, events and routines | ✅ built |
| 4 | 022–023 | The photo map as a map (walls, snap, depth previews, HEIC), click a place to see it | ✅ built |
| **Iteration 5** | **040, 027–035** | **"Refine": hardening first, then a design system and phone shell, undo for every everyday write, fast logging, a truthful Find, the map on a phone, routines you can trust, Lost mode, homes and loans, bulk add and a tested backup** (details below) | ✅ **built** (2026-10-01 to 03) |
| 5 | 006/014–035 Playwright, merge (ADR-0008, reserved), remote backup | Automate the *(manual)* scenarios, merge duplicates, push to a private remote, metric depth | prompts ready (PROMPTS.md §2–5) |
| **6** | **024, 025** | **Google Maps Timeline → suggested events; Google Calendar out (events) and in (packing nudges)** | **planned** (ADR-0009) |
| **7** | **026** | **Phone (built in 054; an outbox for logging without the computer is left) and AI assistants (local MCP: Claude Desktop/Code, Gemini CLI; phone via Claude Code Remote Control)** | **planned** (ADR-0010) |
| **Iteration 6, first slice** | **046–049** | **The assistant pack (habits + one file for your phone's AI + its journal back), Get started with a sample home, retiring the 3D view and photo map, and git-first history with a log you can mine** (details below) | ✅ **built** (2026-10-03) |
| **Iteration 6, inventory & agent slice** | **050–052** | **Git packfile compaction + HEAD-keyed hot cache & hot items (050), containers/stock/warranties/reminders (051), and live stdio MCP server + HTTP Agent Bridge (052)** | ✅ **built** (2026-12-05) |
| **Iteration 6, map slice** | **041** | **Draw rooms and furniture on the plan, templates, and undo for both; the first CI, with browser tests on desktop and phone** | ✅ **built** (2026-12-26) |
| **Iteration 6, map slice** | **043** | **Drag things between places on the plan, and a layer that shows where things get lost** | ✅ **built** (2026-12-26) |
| **Iteration 6, paper slice** | **037, 039** | **A contents and value report as of any day, and QR labels for boxes and places** | ✅ **built** (2026-12-26) |
| **Iteration 6, wardrobe slice** | **053** | **A digital closet from photos, named on this computer, and a lighter app** | ✅ **built** (2026-12-27) |
| **Iteration 6, phone slice** | **054** | **lastseen on your phone: pairing, an installed app that opens without the computer, and the camera (026 part B)** | ✅ **built** (2026-12-27) |
| **Before the phone app** | **055** | **One path for every save, so programs can't erase each other's changes: change 1 of the [design note](../diagrams/design-note.md)** | ✅ **built** (2026-12-27) |
| **Before the phone app** | **056** | **Safe photo and settings files: a cut-off or overlapping write loses nothing: change 2 of the [design note](../diagrams/design-note.md)** | ✅ **built** (2026-12-27) |
| **Before the phone app** | **057** | **Slow work runs as background jobs and never holds up a save: change 3 of the [design note](../diagrams/design-note.md)** | ✅ **built** (2026-12-29) |
| **Before the phone app** | **058** | **A nightly encrypted backup of history and photos that tests itself every week: change 4 of the [design note](../diagrams/design-note.md)** | ✅ **built** (2026-12-29) |
| **Before the phone app** | **059** | **A key per device, and changes signed by it: change 5 of the [design note](../diagrams/design-note.md)** | ✅ **built** (2026-12-29) |
| **Before the phone app** | **060** | **A change sent twice is saved once, and "what changed since?": change 6 of the [design note](../diagrams/design-note.md)** | ✅ **built** (2026-12-29) |
| **The phone app** | **061** | **A React Native app that finds and logs without the computer, and catches up later** | ✅ **first version built** (2026-12-29), not tried on a real phone yet |
| **The catalog** | **062** | **Wardrobe, shoe rack and desk in pictures, with versions of each picture** | ✅ **built** (2026-12-31) |
| **A new look** | **063** | **Pictures first on every page, and every page in one menu** | ✅ **built** (2026-12-31) |
| **The phone app on its own** | **064** | **A home that begins on the phone, works without a network and joins a computer later** | ✅ **built** (2026-12-31), not tried on a real phone yet |
| **Several homes on a server** | **065** | **Accounts by invitation, a folder and an app for each home, and a container to run it** | ✅ **built** (2026-12-31), runs nowhere yet: the host is the owner's choice |
| **Shop-style pictures** | **066** | **Photos out to your own AI app and back onto the right things, with what changed** | ✅ **built** (2026-12-31), with drawings by Claude; not tried in the Gemini, ChatGPT or Claude apps yet |
| **The real product** | **067** | **Brand, model, code and shop links on every thing; buy again, share, and finds from your own AI app** | ✅ **built** (2027-01-01); the search words not tried in the Gemini, ChatGPT or Claude apps yet |
| **Iteration 6** | **036, 038, 042, 044, 045** | **Containers, maintenance and consumables, trips, moving house, a seasonal swap** (see [below](#iteration-6-planned)) | **planned** (PROMPTS.md §11–19) |
| 8 | 007–012 | Photo ingest, re-ID, detection, negative evidence, place recognition, splats | specified (PROMPTS-perception.md) |
| 9 | 013 | gatehouse login: households, then OAuth for devices and a possible remote MCP | specified |

## Iteration 5 (built)

Built in this order, each spec first, failing tests first. 040's fixes landed before any slice.

| Spec | What it added | ADR |
|---|---|---|
| [040](../specs/040-hardening/spec.md) | B-01 to B-20: locks around read-modify-write, typed PATCH bodies, JSON errors everywhere, future-dated checks refused, an interrupted save set aside on start, local-only access, the schema rebuild that also adds columns, non-Latin ids, plan fixes (rooms no longer stacked, overlap warnings, poses carried) | 0011, 0012 |
| [027](../specs/027-design-system-shell/spec.md) | Tokens with `light-dark()`, our own components, a bottom tab bar with Log, a grouped desktop menu, a command palette and shortcuts, toasts with Undo, scoped refresh, theme and *Show git details* | – |
| [028](../specs/028-undo-and-diary/spec.md) | Undo for every everyday write through append-only retractions; History as a diary of sentences | 0013 |
| [029](../specs/029-fast-logging-editing/spec.md) | Place pickers with suggestions, add-and-place in one commit, quick-log choices, inline item edits, Items on phones | – |
| [030](../specs/030-find-and-answer/spec.md) | A "not there" changes the answer, wears count as evidence, place questions ("things in the bag"), a relative score cutoff, pins, recent things and searches, a linked "Latest changes" | – |
| [031](../specs/031-map-and-places/spec.md) | Zoom and pan, a place sheet with Back, one-line rows with Confirm all, move and delete places, an editor with 8 handles, numbers and undo, a calm 3D camera | – |
| [032](../specs/032-routines-lists-wardrobe/spec.md) | A run sheet with a leaving guard, Usually now, the Out card with Back home, routine rhythm, lists that pack only what you ticked and unpack, a wardrobe and categories that work on a phone | – |
| [033](../specs/033-lost-mode/spec.md) | Lost mode: a guided search that re-ranks after every "not here", finds in one commit, places like it, "somewhere else?" from trips, search times learnt from your searches | 0014 |
| [034](../specs/034-homes-and-loans/spec.md) | Where a thing lives, Out of place and Put everything back, lending and borrowing with people as places, Today's Out on loan and Borrowed | 0015 |
| [035](../specs/035-bulk-add-import-export/spec.md) | Add many from typed text or a CSV (Homebox headers too) in one commit with Undo, Export CSV, `make export` / `make restore` | 0016 |

Still open from iteration 5 (all `[ ]` tasks in `specs/027…035/tasks.md`): Playwright checks for the *(manual)*
scenarios (each spec's [HAND] "Playwright checks for …" task names them), and two locator proposals for the owner,
written as diffs and not applied: a higher recall for a check made during a search (033 T8, in its plan.md) and a
`HOME_WEIGHT` prior (034's plan.md).

## Iteration 6, first slice (built)

Asked for directly by the owner, ahead of the planned list below.

| Spec | What it added | ADR |
|---|---|---|
| [048](../specs/048-retire-3d-and-photo-map/spec.md) | The map is the 2D plan only: the 3D view, the photo map, the depth model and three.js removed; old photo-map history still readable; schema 8 | 0018 |
| [046](../specs/046-assistant-pack/spec.md) | `patterns.py` (your week, activities and what they take, where things usually are and land after trips, what moves together), `LASTSEEN.md` / JSON for an AI chat, and its journal imported back as `Via: journal` commits; "X not in PLACE" in the quick log | 0019 |
| [049](../specs/049-git-first-history/spec.md) | History as a git log by default (graph, trailers, `git show` with blobs and diffs), each outing's commit on Events, trailers `Places`/`When`/`Routine`/`Returns`, commit index with when it happened (schema 9), `lastseen log` / `log.jsonl` for mining | – |
| [047](../specs/047-get-started/spec.md) | Get started (rooms → furniture → places you go → things → routines), a sample home with a steady week, and "Start my own home" that sets the sample aside | – |

Open: 046 T7–T9, 047 T6–T7 and 049 T6–T7 ([HAND]: tune the habit thresholds on your own data, Playwright, a real phone round trip).
Next for the pack: serve it live from 026's MCP server, with journal lines as previewed tool calls.

## Iteration 6 (planned)

From the iteration-5 plan's deferred list. Spec numbers are reserved; no spec folder exists yet, so
`scripts/check-scenarios.sh` ignores them until one is written. The next free ADR number is **0023** (0018 retired the photo map, 0019 is the assistant pack; 0008 is
reserved for merging duplicates, PROMPTS.md §3).

| Spec | What | Needs first | Why it waited | New ADR |
|---|---|---|---|---|
| **036-containers** | Things that hold things (a box, a suitcase, a toolbox): put a thing in a box, move the box, and everything in it moves. Also decides whether "In the wash" is a place | 034 (people as places set the "virtual place" rules) | The biggest structural change: dynamic parents or materialised sightings, `PARENT_KIND`, cycle guards, and a locator change (contents follow the box's belief) that is the owner's ([HAND]) | yes: dynamic parents vs one sighting per thing inside |
| **038-maintenance** | Maintenance tasks ("descale the kettle") that say where the spare filter is; consumables and stock (batteries, bulbs) with restock records | – | A new log dir, a new commit kind (`KINDS`, `KIND_LABEL`, a schema bump) and a Today panel. Stock netting over uses touches `usage.py`. Not food (no Grocy clone); document expiry belongs to docpilot | only if stock becomes its own projection |
| **042-trips** | A trip with a temporary place ("Hotel room, Lisbon") and a checkout check before you leave it | 036 (a suitcase is a container), 032 (unpack) | Temporary places that archive themselves need a plan-commit lifecycle | maybe: temporary places |
| **044-moving-house** | A box manifest across two homes | 036, 037 | Lifts the single-Home rule (`PROTECTED_LOCATIONS`, `PARENT_KIND`) | yes: more than one home |
| **045-seasonal-swap** | Swap the wardrobe into storage boxes for the season and back | 036, `season_of` | Small once boxes exist | – |

Folded into other work, not new specs:
- **Shared household attribution** (a `By:` trailer, per-person bags): with 026 in phase 7, next to its `Via:` trailer; it
  touches every commit, the commit index and request headers, and overlaps with gatehouse (013).
- **Weekday checklists with a laundry cross-check** ("PE kit is in the wash"): inside 025, so there is one reminder surface.
- **"Put somewhere unusual?" prompts** (a `locator.novelty()` helper): a [HAND] proposal for the owner's locator rewrite
  (spec 010), then a small UI spec.
- **Locator changes** (a `HOME_WEIGHT` prior, ignoring future checks, container belief): [HAND] tasks in specs 010 and 034.
  The service already refuses future-dated checks (B-05).
- **Playwright for the *(manual)* scenarios of 027–035**: phase 5 above (PROMPTS.md §4), in one pass now that the shell is stable.
- **Novelty in the pack** ("the passport isn't usually in the car"): with the `locator.novelty()` [HAND] proposal.
- **Optional polish**: a self-hosted display font and a stylelint rule for raw colours, once the tokens have been stable a while.

Built since this list was written: 037, 039, 041 and 043. Suggested order for the rest: 036 → 038 → 045 → 042; 044 after 026.

## Why this order
- **Phase 6 before 7:** Timeline and Calendar give events without typing. Phase 7 makes the typing that's left happen anywhere (phone, assistant).
- **Phase 7 before 8:** control is cheap and useful daily. Perception (8) is the big research step.
- **036 first in iteration 6:** QR labels, trips, moving house and the seasonal swap all stand on containers.
- **013 last:** until several people or devices need accounts, pairing tokens on a tailnet are enough.

## Hard rules for 6 and 7
- No coordinates, tokens or raw imports ever enter the world repo (tests check this: SC-024-02, SC-025-01).
- Nothing from Google applies itself: everything is a suggestion you accept.
- No assistant writes without a preview; nothing destructive is exposed; every assistant write is a commit tagged `Via:`.
- lastseen stays bound to 127.0.0.1; the phone reaches it through `tailscale serve`, never `funnel`.
- The tailnet name goes in `LASTSEEN_ALLOWED_HOSTS`, and every client that writes (PWA, MCP) sends `X-Lastseen: 1` (040).

## Hard rules for iteration 6
- Same as iteration 5: git first, then the projection, then the UI; `rebuild()` equals `snapshot()`; every new verb gets a
  `KIND_BY_VERB` entry; every new table or column bumps `SCHEMA_VERSION`; a new log dir goes in `LOG_DIRS` so rebuild and
  undo see it.
- Nothing is deleted from a log: corrections are retractions (ADR-0013).
- `locator.py` stays the owner's: container belief and novelty are [HAND] diff proposals.
- No UI library at all since 048 removed three.js: the QR encoder is vendored pure TypeScript.
