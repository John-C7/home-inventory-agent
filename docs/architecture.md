# Architecture

The picture below is the whole system as of iteration 6 (046–048). The sections after it say what each iteration added,
so read them in order the first time.

```
┌──────────── web/ (React 19 + Vite) ───────────┐
│ Shell: top bar, tab bar, More, palette, toasts │
│ Find · Today · Wardrobe · Map (2D plan)        │
│ Lists · Events · Items · Places · Categories · │
│ Organise · History · Item · Place · Lost mode  │
│ Assistant (046) · Get started (047)            │
│ components/ui (design system) · lib (pure)     │
└──────────────────────┬─────────────────────────┘
                       │ JSON over /api (same origin; Vite proxy in dev); writes send X-Lastseen: 1
┌──────────────────────▼─────────── backend/lastseen ─────────────────────────┐
│ guard.py      LocalOnly ASGI middleware: local Host names, write header (040)│
│ api.py        FastAPI routes, request models, error mapping                  │
│ service.py    World: every read/write, validation, read models               │
│   ├─ history.py    commit timeline, detail, time travel, sentences (020/028) │
│   ├─ events.py     events, routines, run preview, leaving guard (021/032)    │
│   ├─ placeview.py  one place: spots, items, Confirm all (023/031)            │
│   ├─ undo.py       undo a commit by appending retractions (028)              │
│   ├─ lostmode.py   guided search, search records, learnt costs (033)         │
│   ├─ belongings.py homes, put back, loans, people as places (034)            │
│   ├─ bulk.py       Add many: typed/CSV preview → one commit, CSV export (035)│
│   ├─ plan.py       floor-plan geometry, proposed layout, heat (014)          │
│   ├─ context.py    the assistant pack: JSON/Markdown out, journal back (046) │
│   ├─ patterns.py   pure: your week, activities, habits per thing (046)       │
│   ├─ cache.py      HEAD-keyed hot state, query LRU, item frequency (050)     │
│   ├─ inventory.py  containers, stock, warranties, proactive reminders (051)  │
│   ├─ agent_tools.py / mcp_server.py  MCP stdio & HTTP agent bridge (052)     │
│   ├─ usage.py      uses, retractions, today/week/month, streaks (016)        │
│   ├─ quick.py      "used watch and airpods" → a proposed action (016)        │
│   ├─ wardrobe.py   outfits, laundry, suggestions (017)                       │
│   ├─ lists.py      checklists that pack into a place (018)                   │
│   ├─ worldrepo.py  git transactions, log/blob/diff reads, batch cat-file     │
│   ├─ store.py      SQLite projection, commit index, retractions (`_live`)    │
│   ├─ search.py     tokenise → vocabulary match → weighted field scoring      │
│   ├─ locator.py    recency × habits × negative evidence → p(place)           │
│   ├─ taxonomy.py   default categories + keyword category suggester           │
│   ├─ photos.py     EXIF-free re-encode, sha256 content addressing            │
│   └─ seed.py       invented sample home with backdated commits               │
│ backup.py     make export / make restore: a self-checked archive (035, CLI)  │
└──────────┬───────────────────────────────┬───────────────────────────────────┘
           │ 1. commit                     │ 2. project
   data/world (git, source of truth)   data/lastseen.db (disposable)   data/blobs (photos)
                                       data/config (local settings: sample.json, 047)
```

## Write path

1. `World.record_sighting()` validates the item, the place, the time (not in the future), the source and the photo.
2. `repo.transaction(message)` remembers the original bytes of every file it touches, appends the JSONL record, rewrites `items/<id>.yaml` if `last_seen` moved forward, then runs `git add` and `git commit -- <paths>`.
3. On any failure the files are restored byte-for-byte and `WorldWriteError` → HTTP 503. The projection hasn't been touched yet.
4. On success, one `git cat-file --batch` call resolves the new blob ids, and the projection is updated with the commit sha.

## Read path

- Lists, counts and search read the projection only.
- Version history reads git directly: `git log -- items/<id>.yaml`, then one `cat-file --batch` for every version's blob and content. The change type (created / moved / seen_again / edited) comes from comparing neighbouring versions.
- Startup: if `meta.head` ≠ the repo's HEAD (for example after you edited the world repo by hand), the projection is rebuilt from files, and sighting → commit links come from one `git log -p` pass.

## Why these shapes

- One file per item, so `git log -p items/watch.yaml` *is* the item's history, and blob ids version exactly one item.
- JSONL per day for sightings, so appends never conflict and files stay small.
- A projection instead of querying git, because git is a history store, not a query engine (ADR-0002).

## Iteration 2 additions

- **World mixins.** `World` composes `PlanMixin`, `UsageMixin`, `WardrobeMixin`, `ListsMixin`, `QuickMixin` and `ScanMixin`. Every write still goes through `repo.transaction()` and then the store.
- **New world files:**
  - Append-only logs: `uses/`, `laundry/`.
  - Small lists stored whole: `outfits.yaml`, `lists.yaml`.
  - One document per room: `scans/<room>.yaml`.
  - Additive fields: `geometry` on locations; `purchase` and `wardrobe` on items, left out of the YAML while empty.
- **Rebuild** covers all of them, and `Store.snapshot()` includes them (SC-003-05, SC-014-08, SC-016-12, SC-017-10, SC-018-05).
- **Derived files** (`data/maps/`) are keyed by content. The depth cache depends on the photo, the model and the pipeline version. The map's build key also covers the poses, so moving a photo re-lifts it without re-running the network.
- **SQLite:** one connection per thread, with WAL (ADR-0004). FastAPI serves sync endpoints from a thread pool, and a shared connection returned corrupted rows under concurrent page loads.

## Iteration 3 additions

- **More mixins.** `World` also composes `HistoryMixin` (020) and `EventsMixin` (021).
- **Structured commits** (ADR-0006). Each message has a subject, one body line per object, and `Kind:` / `Event:` / `Items:` trailers. A `commits` index in SQLite is written by `WorldRepo.on_commit` and rebuilt from one `git log -p` pass. A `schema` meta key makes old databases rebuild once.
- **Events** (ADR-0007). `events/YYYY/MM/DD.jsonl` plus ordinary sightings plus one rewritten item file per object, all in one commit. Routines live in `routines.yaml`.
- **The photo map, cleaned up** (019):
  - depth edges are dropped;
  - the floor is drawn backwards (each cell projected into each photo), and things are splatted forwards;
  - headings of 12° or less are straightened in the derived map only;
  - the room box is in the build key, and moving a room carries its photo poses in the same commit, then re-lifts from the depth cache.
- **The dashboard's `index.html`** is served with `Cache-Control: no-cache`, and hashed assets as immutable, so a browser never keeps running an old bundle.

## Iteration 4 additions

- **Map structure** (022): walls are fitted as 2D segments (RANSAC on wall-height points), straightened to the plan's axes within 15° and merged. Furniture detection ignores points on the walls as measured. A per-photo snap proposes the pose that puts its walls on the drawn ones. Each photo stores its camera, so a box can be projected into the photo.
- **Place view** (`PlaceViewMixin`, 023): one call gathers a place's spots (top to bottom), items, likely items, photos with the place outlined, and recent commits (`places_any` over the place and everything inside it).
- **HEIC uploads** are converted with macOS `sips` before EXIF is read and stripped.
- **Next** (then): phases 6–7 (Google Timeline and Calendar, phone, MCP), planned in `docs/roadmap.md`, with ADR-0009 and ADR-0010 proposed.

## Iteration 5 ("refine": 040, 027–035)

Iteration 5 changed little of the core shape (git first, projection second) and a lot of what sits on it. It
made every everyday write reversible, made the dashboard usable on a phone, and added four new uses that only
needed new append-only logs. Built in this order: 040, then 027 to 035.

### Hardening (040)

- **Locks and checks.** Read-modify-write happens under a lock (since 055 in the save gate, below; `_mutate_list` for
  whole-list files). PATCH bodies are typed, timestamps go through `parse_when`, and every error is JSON.
- **Crash recovery** (ADR-0011): anything uncommitted in the world repo is copied to `data/recovered/<time>/` on
  start (with a README.txt listing it), and the tree is reset to HEAD.
- **Local only** (ADR-0012): `guard.LocalOnly`, a pure ASGI middleware in front of everything, refuses other `Host`
  names (DNS rebinding) and writes without `X-Lastseen: 1` or from another `Origin` (cross-site requests).
- **Schema rebuild** (B-12): `Store.__init__` drops every projection table when `meta.schema` differs from
  `SCHEMA_VERSION`, so a new column arrives with a clean rebuild from git, not a half-migrated table.
- **The plan.** `plan.room_layout()` is the one place that decides where undrawn rooms go (below the drawn ones);
  `save_plan` uses it before and after a change to carry photo poses, and warns about overlapping rooms.
- **Fewer passes.** Organise finds duplicates with one `rapidfuzz.process.cdist`; the place view scores only
  things ever seen in the place; a sighting reuses the blob its commit resolved.

### Undo and retractions (028, ADR-0013)

Nothing is ever removed from a log. `POST /api/commits/{sha}/undo` (`undo.py`, `UndoMixin`) writes **one new
commit** that:
1. reads the original commit's patch to find every record it added to a log, and appends a retraction
   `{"id": "x_…", "retracts": "<record id>", "item": …, "recorded_at": …}` to the same day file;
2. rewrites each item whose `last_seen` came from a retracted sighting, using the newest live sighting left
   (`last_seen_block`, `newest_sighting`);
3. says what it did: subject `undo <verb>: …`, a body line per object, and the trailer `Undoes: <sha>`
   (kept in the index as `commits.undoes`). Its kind is the kind of what it took back.

Reads skip retracted records everywhere through one SQL fragment, `store._live(table)`; retractions live in
their own `retractions` table. What can be undone is decided in one place,
`UndoMixin._undo_problem`, which both the endpoint and History's `undoable` flag call: an everyday kind
(`UNDOABLE_KINDS`) or an `item: add`, younger than `UNDO_HOURS` (24), not itself an undo, not already undone,
and not taken back since by a later change (a returned loan or a trip's way back must be undone first). Undoing an `item: add`
archives what it created and takes back merged names and tags (`_undo_add`, 035). Catalogue edits are undone in
the browser by PATCHing the old values back.

History (`history.py`) also turns each commit into a sentence from your side ("You saw Water bottle in your
bag") with the pure `describe()`, and lists an item's `field_changes` in words. Hashes and blobs only show
with *Show git details* on.

### Fast logging and a truthful Find (029, 030)

- `item: add <name> @ <place>` creates the item and its first sighting in **one** commit through
  `_write_sightings(…, new_items=)`. `GET /api/locations/recent` and the locator's top places feed the
  pickers' *Suggested* group (`web/src/lib/suggest.ts`).
- The quick log's preview takes `choices` (pick the fob over the keys, or both), flags a repeat use, and says what
  it did in the past tense.
- Find: a check newer than the last sighting (`checked_not_at`) moves the answer to the next place on every page;
  a wear or a use counts as touch evidence (`last_touched`); `search.place_query()` answers "things in the bag"
  with a place card; results below a share of the top score are cut. Items gain `pinned` (an `item: pin` catalogue
  commit) and Find shows recent things and searches (`lib/recentSearches.ts`, browser storage).

### Map and places (031)

- `PATCH /api/locations/{id}` can move furniture to another room or a spot onto other furniture (`place: move …`);
  `plan.carry_box` keeps the box's size and offset, pulled inside the new room. Deleting a place says every reason it
  can't go yet (B-09).
- `POST /api/places/{id}/confirm` is **All still here** / **Confirm all**: one `seen: N items @ Place` commit.
- The plan's zoom, pan, handles and keyboard maths are pure in `lib/planEdit.ts`; the place sheet (`PlaceSheet.tsx`)
  is non-modal and opened by `?place=`, a soft param (`SOFT_PARAMS` in `lib/route.ts`) that doesn't remount the
  page, so the 3D camera and unsaved edits survive. The 3D scene updates in place after a write.

### Routines, lists, wardrobe (032)

- `POST /api/routines/{id}/run?dry=1` answers what a run would move and what you'd probably miss (the leaving guard:
  critical things that went out before, things that came on most runs, things on a list that packs into the
  destination) and writes nothing. The real run takes `skip` and `add`. `GET /api/events/open` drives Today's Out card.
- Packing needs an explicit choice (`items` or `everything`); `POST /api/lists/{id}/unpack` is an `unpacked:` sighting
  commit back to where each thing was before (`unpack_to`).
- Routine rhythm (`usual_days`, `around`) and the wear streak are computed on the server.

### Lost mode (033, ADR-0014)

`lostmode.py` (`LostModeMixin`). A search **in progress is not stored**: it is the ordinary checks you log, each
carrying a `session` key `qs_<start>_<hex>` (the id holds the start time, so a reload carries on from the address).
A **finished** search is one record `q_…` in `searches/YYYY/MM/DD.jsonl` (where you looked, in order, the result),
written inside the find's `found:` commit or as one `searched: … (gave up after N stops)` commit. The order is the
locator's `likely` + `search_order`; lost mode only moves places ruled out (this session or the last day) to the
end and appends places the thing was seen before. `observed_costs` learns seconds per place from the records, and
Organise *suggests* a new `search_cost_s` after 3 searches; nothing applies itself.

### Homes and loans (034, ADR-0015)

`belongings.py` (`BelongingsMixin`). Items gain `home` (a place id) and `owner` (a person's id; none means yours).
A **person is a place** of kind `person` under Home, named as typed, with no contact details (a name holding an
email address, a phone number or a link is refused). A loan is a sighting at the person **plus** a record in
`loans/YYYY/MM/DD.jsonl`; getting it back appends a close record `lc_…` with `closes: <loan id>`. A loan is open
while no live close record names it, so undoing a return reopens it with no extra code. Only a loan can put a thing
at a person: sightings, events, routines and lists refuse one with `use_loans`. `with_person` certainty is set in
`service.likely()`, outside `locator.py`. **Put everything back** is one `put back:` commit with a sighting at each home.

### Bulk add, CSV and backups (035, ADR-0016)

- `bulk.py` (`BulkMixin`): `POST /api/items/bulk/preview` parses typed text ("two extension leads" → two rows) or a
  CSV (lastseen's own headers or Homebox's) and writes nothing; `…/apply` checks every row again and writes **one**
  `item: add N items` commit through `_write_sightings(…, new_items=, patches=)`, all or nothing.
  `GET /api/export/items.csv` is a pure read.
- `backup.py` is a CLI, never run inside the server: `lastseen export` (`make export`) bundles the world repo, clones
  the bundle into a temporary folder, rebuilds a projection there and writes `MANIFEST.json`, `world.bundle`,
  `items.csv` and the referenced `blobs/`. `lastseen restore` (`make restore`) writes only to a new or empty
  folder, compares the commit and every count with the manifest, and empties the folder again on any mismatch.
  `data/config`, `data/imports`, `data/maps`, models and the projection are never in an archive.

### The web design system and shell (027)

- **Styles** in `web/src/styles/`, in cascade layers `tokens, base, components, pages, utilities` (utilities in their
  own file, imported last, because the minifier orders layers by first appearance). `tokens.css` defines every
  colour once with `light-dark()`; `<html data-theme>` pins a side (`lib/theme.ts`, storage guarded with try/catch).
  Each hue has a fill token and an `-ink` text twin; `styles/contrast.test.ts` checks 19 pairs in both themes.
  Type, space and radius come from scales; touch targets are 44 px under `(pointer: coarse)`, where inputs are at least 16 px so iOS doesn't zoom.
- **Components** in `web/src/components/ui/`, all imported from `components/ui.tsx`: `Button`/`IconButton`, `Chip`/
  `Pill`/`Count`, `Card`/`Kbd`, `Dialog`/`Sheet`/`PromptDialog`/`ConfirmDialog`, `Tabs`/`Segmented`, `Combobox`,
  `Menu`, `InlineText`, `Skeleton`, `EmptyState`/`ErrorState`, `Async` (loading, error with Try again, data),
  and a vendored inline-SVG `Icon` set. Feature components (`PlacePicker`, `ItemPicker`, `RunSheet`, `LendSheet`,
  `AddManySheet`, `PlaceSheet`, …) are built from them.
- **Shell** in `components/Shell/`: `TopBar` (a menu down the side from 860 px with every page, from `nav.ts`; a bar on a phone), `TabBar` (under
  860 px: Find · Catalog · Log · Things · More), `MoreSheet`, `SettingsPopover` (theme, *Show git details*),
  `HealthBanner`; `CommandPalette.tsx` (Ctrl/⌘ K) and `lib/shortcuts.ts` (`/`, `L`, `N`, `?`, `g f/t/i/m`, Ctrl/⌘ Z).
- **Writes and refresh.** A write calls `changed(message, {scopes, undo})` from `app-context.tsx`: the toast queue
  (`lib/toastQueue.ts`) shows the message with **Undo**, and only reads whose scope was bumped fetch again
  (`lib/refresh.ts`: items, places, categories, uses, events, lists). A failure calls `fail(e, retry)`. `lib/undo.ts`
  calls the undo endpoint; `lib/gate.ts` stops a double tap sending a write twice.
- **Pure helpers** in `web/src/lib/` have vitest tests (dev only, `npm --prefix web run test`), each naming its
  scenario id in a string so `scripts/check-scenarios.sh` finds it.

### Data added in iteration 5

| Where | What | Spec |
|---|---|---|
| every log dir | retractions `{"id": "x_…", "retracts": …}` appended next to the records they take back | 028 |
| `searches/YYYY/MM/DD.jsonl` | finished lost-mode searches `q_…` (stops in order, result, session) | 033 |
| `loans/YYYY/MM/DD.jsonl` | loans (who, direction, due, from) and close records `lc_…` (`closes`) | 034 |
| `checks/…` | an optional `session` key (`qs_…`) on a check made in lost mode | 033 |
| `items/<id>.yaml` | optional keys `pinned` (030), `home`, `owner` (034), left out while empty (`OPTIONAL_ITEM_KEYS`) | 030, 034 |
| `locations.yaml` | places of kind `person` (`PARENT_KIND["person"] = "home"`) | 034 |
| `data/recovered/<time>/` | outside git: files set aside after an interrupted save | 040 |

`worldrepo.LOG_DIRS` is now `sightings, checks, uses, laundry, events, searches, loans`; `rebuild()` and the undo
read every one of them. Projection tables added: `retractions`, `searches` (with `session`), `loans` (with
`closes`), plus the column `commits.undoes` and the item fields above. `store.SCHEMA_VERSION` went from 3 to 7
(4 retractions + undoes, 5 pinned, 6 searches, 7 loans + home/owner).

### Commit verbs added in iteration 5

All in `worldrepo.KIND_BY_VERB`:

| Verb | Kind | Example |
|---|---|---|
| `undo <verb>` | the kind it takes back | `undo seen: House keys @ Kitchen / Counter` (trailer `Undoes: <sha>`) |
| `found` | move | `found: Passport @ Room 1 / Wardrobe / Top shelf` |
| `searched` | check | `searched: Passport (gave up after 4 stops)` |
| `put back` | move | `put back: Scissors → Kitchen / Counter / Drawer 1`, `put back: 3 items` |
| `lent` / `borrowed` | move | `lent: Drill → Sam`, `borrowed: Tent ← Priya` |
| `returned` / `gave back` | move | `returned: Drill ← Sam`, `gave back: Tent → Priya` |
| `unpacked` | move | `unpacked: Passport ← Bag` |

New subjects under existing verbs: `item: add <name> @ <place>` and `item: add N items` (029, 035, undoable),
`item: pin` / `item: unpin` (030), `item: home …` / `item: no home for …` (034), `place: move … → …` (031),
`seen: N items @ <place>` (031's Confirm all).

## Iteration 6, first slice (046–049)

### Retired: the 3D view and the photo map (048, ADR-0018)
`depth.py`, `mapping.py`, `scans.py`, `House3D.tsx` and three.js are gone, with `/api/map/*`, `lastseen models`, `make depth`
and the `scans` projection table. `rebuild()` no longer reads `scans/`; older repos keep it in history, `scan:` commits still
read as sentences, and `backup.py` still includes the photos they name. `plan.py` no longer carries photo poses: a plan
save writes `locations.yaml` only. The map is `PlanSvg` in `view`/`edit` mode.

### The assistant pack (046, ADR-0019)
```
store (live sightings, events, checks, uses) ──► patterns.History ──► patterns.analyse()   (pure)
                                                                          │ coverage · activities · week · things · rules
World.context_pack(days, people, notes) ◄───────────────────────────────┘ + item_view/likely per thing + places + diary
        │ JSON (lastseen.context v1)        render_markdown() → LASTSEEN.md (instructions … ## Journal)
        ▼
  phone AI chat ── answers from the file, writes "- 2026-10-04 08:10 · put water bottle in the car"
        │
        ▼ paste / upload / `lastseen journal FILE`
parse_journal() ─► journal_preview(): quick_parse per line, "already in" by commits.via ─► journal_apply():
   for each ready line, oldest first:  with repo.via("journal <hash>"): World.quick(text, apply=True, when=at)
```
- `patterns.py` is pure like `locator.py`: place names come in as a `{id: phrase}` map, times in a given tz.
- `WorldRepo.via()` sets a thread-local; every `Transaction` made inside gets `Via: journal <12 hex>`; `describe()` reads it
  into `commits.via` (validated by `SAFE_VIA`); `Store.commits_via(refs)` answers "which lines are already in".
- The quick log gained one sentence, "X not in PLACE" (intent `check`), matched before every other form.

### Get started (047)
`World.create_places(rows)` makes rooms, furniture, spots and places you go in one `place: set up N places` commit, parents by
row key or id, reusing a same-named place under the same parent. Things go through bulk add (035) with `home` = where they
are; routines through `create_routine`. `seed(world, rhythm=True)` (the dashboard's and `make seed`'s sample) runs the routines
on a steady week and writes `data/config/sample.json`; `World.leave_sample()` moves the repo to `data/set-aside/sample-<time>/`,
re-initialises `self.repo` and rebuilds, and refuses without the marker.

### Git-first history and the mining log (049)
`worldrepo.record_facts(records)` reads what a commit's appended records say: the places, the earliest time (when it
happened), an event record's `routine` and `returns`, and each sighting's move. `Transaction` keeps the records it appends
and writes them as trailers after `Items` (`Places`, `When`, `Routine`, `Returns`); `describe()` computes the same facts
from the patch, so commits from before 049 are indexed alike. The commit index stores `happened_at`, `weekday`, `hour`,
`routine`, `returns` and `moves` (schema 9). `HistoryMixin.commit_log()` walks the index oldest first and replays moves
(`from` = where the thing was before; undone commits don't move anything): `GET /api/commits/log.jsonl`, `lastseen log`.
On the web, `components/CommitDetail.tsx` (`CommitView`, with a `git` switch) is shared by History (Git log by default,
`lib/gitlog.ts`) and Events (**What happened in git**).

### Data and verbs added
| Where | What |
|---|---|
| trailers `Places:`, `When:`, `Routine:`, `Returns:` (049) | on every new commit whose records name them |
| `commits.happened_at/weekday/hour/routine/returns/moves` (schema 9, 049) | when and what, for every commit |
| `commits.via` (schema 8) | `journal <hash>` for a change imported from an assistant's journal |
| `data/config/sample.json` | marks the sample home (outside the world repo, never in a backup) |
| `place: set up N places` | Get started's batch of places ("You set up N places"), kind `plan` |
| `Via:` trailer | on any commit made by a journal import |

## Iteration 6, paper slice (037, 039)

### Contents report
`ReportMixin.contents_report(as_of, by)` lists what's yours with its price, serial, warranty and receipt. Today it reads the
projection; a past day reads `items/`, `locations.yaml` and `categories.yaml` at that day's last commit with one `cat-file --batch`,
leaving out sightings taken back since (ADR-0023). The page, `lastseen report`, the CSV and the MCP tool all call it. A receipt is
a photo named by `purchase.receipt_ref`, so `backup.referenced_blobs` counts it.

### QR labels
`lib/qr.ts` turns text into a square of booleans (byte mode, versions 1–10), `lib/labels.ts` places labels on an A4 sheet in
millimetres, and `pages/Labels.tsx` draws that sheet once for the screen and the printer, in a `--mm` unit. `labels.py` keeps the
address the codes start with in `data/config/labels.json` and says whether the host guard would let a phone in (ADR-0024).

## Iteration 6, map slice (041, 043)

### Drawing and templates
`PlanMixin.add_places(label, rows)` (`POST /api/plan/places`) takes rooms, furniture and spots with their boxes and writes one
`place: add <label> with N spots` commit. It shares its row checks with Get started's `create_places`, but numbers a name that's
taken instead of reusing the place, and saves a suggested room's box when furniture goes in it. `UndoMixin._undo_places` takes
such a commit back (ADR-0022): the difference between `locations.yaml` at the commit and its parent says what was made.
On the web, `PlanSvg` has a third mode, `draw`; the snapping, the rubber band and the search for a free wall are pure in
`lib/planDraw.ts`, and the furniture, rooms and homes are data in `lib/planTemplates.ts`.

### Moving things, and where they get lost
`PlanSvg`'s fourth mode, `move`, fans out what's on a piece of furniture as labels and carries one with pointer events; the drop
target (an open list, then furniture, then the room) is pure in `lib/planMove.ts`. A drop posts an ordinary sighting.
`GET /api/plan/lost` tallies `searches/` per place: the find counts for its place and every "not here" as a miss, undone
searches left out. The plan paints it in four steps with the number on each box, and `LostList` says it in words.

### CI and browser tests
`.github/workflows/ci.yml` runs `make check`, then Playwright against two temporary homes: an empty one (`inventory.spec.ts`)
and the sample (`plan`, `move`, `report` and `labels.spec.ts`, desktop and phone). Screenshots in light and dark are kept as an artifact for 14 days.

## Known limits

- One save at a time, across all programs (055). Fine for one household.
- The sample seed makes ~200 commits (~20 s) because every write is a real commit.
- The assistant pack is a snapshot: an assistant answers from it until you import its journal and download a fresh one.
  Habits are counted, not modelled: shares and medians over 30/90/365 days (046).
- Search scores every item in memory. That's fine below ~10k items (SC-004-09 budget: 150 ms for 2k).
- Undo works for a day and only for everyday changes (and adds). Catalogue edits are undone by editing them back
  (the browser's Undo PATCHes the old values); a server-side undo for `item: edit` is 028 T9 ([HAND]).
- `rebuild()` reads the working tree, which is safe because it holds the shared lock and sets a cut-off save aside first
  (ADR-0011, ADR-0027); reading from HEAD instead is 040 T13.
- The *(manual)* scenarios of 027–035 are checked by hand until the Playwright pass (roadmap phase 5).

## One save gate (055, ADR-0027)

```
dashboard, phone ─ api.py ─┐            ┌ lock (this program, then all) ─ set aside a cut-off save ─ catch up ┐
assistant ─ mcp_server.py ─┼─ @saves ──>│ read, check ─ files + commit ─ SQLite, in one transaction          │─> unlock
command line ─ cli.py ─────┘            └────────────────────────────────────────────────────────────────────┘
```

- `savegate.py`: `World.saving()` and `@saves`. A save that calls another is already inside. `quick(apply=True)`, `run_routine` and the
  assistant's `apply_inventory_action` enter it too, so what they understood or previewed still holds when they save.
- `worldrepo.py`: the shared lock (`.git/lastseen.lock`), whose turn is next (`lastseen.turn`), and the mark of a save under way
  (`lastseen.saving`). `transaction()` refuses a `World`'s commit from outside the gate.
- `data/.starting.lock` lets one program at a time open or set up the folder (`worldrepo.starting`).
- `store.py`: `writing()` makes one SQLite transaction of everything a save copies.

## Safe photo and settings files (056, ADR-0028)

- `safefile.py`: `write_atomic` (write beside, sync, move over), `locked`, and `settings_lock` for `data/config/.settings.lock`,
  held from reading a settings file to writing it back.
- `photos.py`: `data/.photos.lock` around writing and removing a blob; a blob that doesn't match is rewritten; clean-up leaves
  blobs younger than `GRACE_S` (a day) and removes old temporary files.
- `POST /api/photos` and `/api/events/photo` are plain `def`s, so shrinking a picture doesn't hold up other requests.

## Slow work (057, ADR-0029)

- `jobs.py`: `KINDS` (pack, push, clean, archive, remind), each with a time limit; `do` runs one, in turn with other programs
  (`data/.jobs.lock`), and notes how it went; `JobRunner` is the worker in the API server, with its list in `data/config/jobs.json`.
- `proc.py`: `time_limit` and `run`. `WorldRepo.git` goes through it, so any git inside a job is stopped when the time is over.
- `storage.py`: packing, archiving, photo clean-up and the numbers in Settings, as `StorageMixin`.
- Nothing slow holds a lock that a save needs, except squashing.

## The nightly backup (058, ADR-0030)

- `nightly.py`: `Vault` is one backup folder (`photos/`, `archives/`, `backups/<n>-<when>/history.0000` and `manifest`), `setup`, `status`, `restore_folder`;
  its settings and the recovery key are in `data/config/backup.json`.
- `crypt.py`: `Keys` (the recovery key: `seal`, `unseal`, `name`) and `lock` / `unlock` (a passphrase). All of it `cryptography`.
- `backup.py`: `take_snapshot` (bundle, clone, rebuild, count, find the photos) and `put_back` (clone, photos, rebuild, compare) serve
  the export, the nightly backup and both restores.

## Iteration 6, phone slice (054, ADR-0026)

```
phone ── https, your tailnet ──> tailscale serve ──> 127.0.0.1:8000 ──> guard.LocalOnly ──> api
                                 (adds X-Forwarded-*)                    name allowed? paired or token? a computer-only write?
```

- `devices.py`: a one-time code in memory, a key per phone kept as a hash in `data/config/devices.json`.
- `guard.py`: decides what is this computer (loopback `Host`, no forwarding header), then pairing, then the older write checks.
- 059 (ADR-0031): the guard runs before `household_actor` and leaves the paired name in `scope["lastseen_by"]`. An app pairs with
  `"app": true` and sends its key as `Authorization: Bearer`.
- 060 (ADR-0032): the middleware `once` turns `X-Lastseen-Op` into `repo.as_op(Op)`, the save gate looks it up (`_not_again` raises
  `AlreadySaved`), and `transaction` writes it to `ops/` in the same commit. `changes.py` answers "what changed since" from the commit
  index. `phone_api.py` writes and checks `docs/api/phone-v1.json`.
- 061 (ADR-0033): `mobile/` is the React Native app. `src/core`: `client.ts` (fetch, pairing), `copy.ts` (the copy, with your waiting changes on top),
  `outbox.ts` (what to send and what an answer means), `phone.ts` (one sync at a time: send, then pull), `search.ts`. `src/app` holds the screens.
- `web/public/sw.js`: page from the computer first and the kept one after 4 s; hashed files from the cache first; `/api/` never.
  Registered by `lib/pwa.ts` only in a build opened under another name.
- `components/PairScreen.tsx` replaces the whole shell on any `not_paired` answer. `components/PhotoPick.tsx` is every photo field.

## Iteration 6, wardrobe slice (053)
`digitise.py` (a mixin of `World`) takes one photo: `photos.py` cleans and stores it, `closet.py` or `vision.py` cuts the garment
out, and the cut-out is stored as a `.webp` blob. `vision.py` turns the cut-out into a vector and compares it with the words'
vectors in `closet_labels.npy`, and with the garments already here. The answer is only a suggestion; the browser shows it in
fields, and `add_garments` writes what you kept as one commit. In the web app `lib/closet.ts` groups and filters, and
`lib/garmentArt.ts` holds the drawings for garments without a picture.

## The catalog (062)
`catalog.py` (a mixin of `World`) says which collection a thing is in (from its category, or its `collection`), and makes the rows the
wardrobe, the shoe rack and the desk all show. It also adds, shows and removes versions of a picture. `Catalog.tsx` is the cabinet,
`Collection.tsx` the rack and the desk, `ClosetAdd.tsx` adds from photos to any of them, and `lib/thingArt.ts` draws what has no photo.

Since 063 the same pictures are everywhere: `ThingPlate` (in `ThingPicture.tsx`) puts a thing on a light plate, small in a row, large beside an answer. Whatever lists things has to send `name`, `category`, `color`, `photo` and `picture`.

## The phone app on its own (064, ADR-0036)
A home that began on the phone is an empty copy (`head: ""`) with everything in the outbox; `use()` (pairing) sends it. `core/rows.ts` turns
the state into rows and writes the difference in one transaction. `core/start.ts` has the rooms and guesses a category from the backend's
keywords (`start.json`, generated). `core/pictures.ts` fetches each picture once after a sync. A photo is uploaded first (`upload` in
`phone.ts`), then its op becomes a fixed request. `mobile/src/art/` is a copy of the dashboard's drawings, kept the same by a test.

## Several homes on a server (065, ADR-0037)
`lastseen host serve` runs `hosted.Front`, a small ASGI app. It checks the host name, the size and where a change comes from, then finds the
account (`accounts.py`, a session cookie) or the phone (`<home>.<key>` as a bearer), takes that home open (`Homes`, at most 24, the idle ones
close) and calls its own `create_app(folder, address=…)`. There `guard.HomeOnly` stands where `LocalOnly` does on a computer: it refuses what
works on the server's files. `/api/account/*` and pairing are answered by `Front` itself. It serves the dashboard with a `<meta>` that says it's
hosted, and a content policy. `host_cli.py` is for whoever runs the server. `deploy/` has the container, and CI starts it and uses it once.

## Shop-style pictures (066)
`studio_packs.py` (a mixin of `World`) makes a pack: what went out is remembered in `data/config/studio.json`, and each picture is made when it's asked for,
from the original photo. A result is stored as two blobs (the whole picture, and a 480 px cut-out) and compared with the things in that pack; saying yes adds
an improved version to each in one commit. `studio.py` has the maths and the words, without files. `drawings.py` is the same for Claude, which answers in SVG code: it builds a clean drawing from listed
shapes only, and the browser makes the picture (`lib/drawing.ts`). In the web app `lib/studio.ts` places all results at once,
`Studio.tsx` is the page, and `PictureVersions.tsx` chooses which picture shows on a thing's own page.

## The real product (067)
- `products.py` holds all of it. `clean_url` decides what a shop address is; `product` is what an item keeps (`{code, links: [{url, title, similar}]}`, an optional key
  of the item file, projected with it); `about` is the one place that says what an AI app may be told; `words` and `read` are the way out and back.
- `lib/product.ts` has the same address rules for the web and is copied to `mobile/src/core/product.ts`. `tests/fixtures/links.json` holds the three to one answer.
- A pack remembers `details: true` and names the products when its words are made, so a detail added later is in them.
- `POST /api/products/accept` writes one commit (`item: product …`) and answers what was `before`, which Undo puts back.
- The phone's copy has `product` (`PHONE_SHAPE` 3). `keepsProducts` hides the fields with a computer that isn't updated yet, because that one refuses them.
- A low-stock reminder carries `link`, the page of the very product.
