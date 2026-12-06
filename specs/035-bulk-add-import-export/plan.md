# 035 plan: bulk add, CSV import and export, and a backup you can restore

| Piece | Where |
|---|---|
| `BulkMixin`: `bulk_preview` (typed text or CSV → rows), `bulk_apply` (one commit), `export_csv`; pure helpers `parse_typed`, `parse_count`, `singular`, `read_csv`, `header_key`, `csv_cell` | `backend/lastseen/bulk.py` (new) |
| `_write_sightings(…, new_items=)` writes every new item, placed or not, so unplaced rows and **Same thing** edits land in the same commit | `backend/lastseen/service.py` |
| Undo of an `item: add` commit: archive what it created, retract its sightings, take back the other names and tags it added; `_undo_problem` lets adds through; the message after it | `backend/lastseen/undo.py` |
| `WorldRepo.added_and_changed(rev, "items")` (`git diff-tree --root`), `WorldRepo.bundle(path)` (`git bundle create --all`) and `bundle_heads(path)`, validated arguments only | `backend/lastseen/worldrepo.py` |
| Diary: "You added 5 things at shelf 2 of the garage", "… in several places", "You undid: added Drill, …" | `backend/lastseen/history.py` |
| Export and restore: whitelist archive, temporary clone for a self-check, sha256 per part, restore into an empty folder | `backend/lastseen/backup.py` (new) |
| `lastseen export`, `lastseen restore` | `backend/lastseen/cli.py`, `Makefile` |
| `POST /api/items/bulk/preview`, `POST /api/items/bulk/apply`, `GET /api/export/items.csv` | `backend/lastseen/api.py` |
| Tests | `backend/tests/test_bulk.py`, `backend/tests/test_export_restore.py` |
| ADR | `docs/adr/0016-a-portable-export-and-a-restore-drill.md` |
| Pure web helpers (+ vitest): the words after an add, the preview's summary, the apply body, errors onto rows | `web/src/lib/bulk.ts`, `web/src/lib/bulk.test.ts` |
| `<AddManySheet>`: list or file → preview rows → apply, with Undo | `web/src/components/AddManySheet.tsx` |
| `openAddMany({file})` in the app context, the sheet in the shell | `web/src/app-context.tsx`, `web/src/App.tsx` |
| Items: **Add many**, ⋯ › Import a CSV… / Export CSV | `web/src/pages/Items.tsx` |
| Find's empty home: **Add many things at once**, **Import a CSV** | `web/src/pages/Find.tsx` |
| Settings › **Back up…** with the commands | `web/src/components/Shell/SettingsPopover.tsx`, `web/src/components/BackupDialog.tsx` |
| Command palette: "Add many things", "Export CSV" | `web/src/lib/palette.ts` |
| Types | `web/src/types.ts` |
| Styles | `web/src/styles/pages.css` (bulk add block) |
| README, CLAUDE.md, roadmap | |

## Decisions
- **Preview, then apply, and the apply re-checks everything.** The preview is a read; the rows the browser sends back are
  untrusted and checked again in full before anything is written. A bad row rejects the whole batch with every problem by
  row number, so a half-imported spreadsheet can't happen.
- **One commit.** New items (placed or not), their first sightings and the edits of **Same thing** rows go through
  `_write_sightings(…, new_items=, patches=, force_body=True)`: one `item: add` commit with a body line per object. The
  subject is `item: add 5 items @ Garage / Shelf 2` when every placed row is at one place, `item: add 5 items (several
  places)` when they're spread out, `item: add 5 items` when none is placed, and the single-add subject for exactly one new
  thing. A batch that only merges is `item: edit 2 items (from a list)`.
- **Undo extends 028 instead of archiving item by item.** An `item: add` commit can be undone for 24 hours, from the toast or
  History, in one commit (`undo item: add …`, kind `catalogue`): the things it created are archived (nothing is deleted, and
  **Show archived** brings them back), its sighting lines are retracted (ADR-0013), and the other names and tags a **Same
  thing** row added are removed again, leaving anything added since. Which items were created is read from git
  (`git diff-tree --root --diff-filter=A`), only when undoing, so History's list stays a projection read. A single add
  (029) undoes the same way from History; its toast keeps archiving the one thing.
- **Counts, plurals and a trailing place.** A leading count ("2", "2x", "two", "a couple of") or a trailing one ("x2") makes
  that many rows: the first keeps the name, the others get " 2", " 3" (the Homebox `Quantity` column does the same).
  A counted plural is made singular on its last word ("extension leads" → "Extension lead", "batteries" → "Battery",
  "torches" → "Torch"); an uncounted name stays as typed ("Allen keys"). The first letter is capitalised, a leading "my",
  "the" or "a" is dropped, and new lines split like commas. With no place picked, "… on shelf 2" at the end is read with
  the quick log's place matcher.
- **Matching a place is strict for files.** Id, then the exact path ("Garage / Shelf 2", "/", "›" or ">" between parts),
  then a ≥ 90 `token_sort_ratio` against the place's name, phrase and path; two places that score the same are a warning,
  not a guess. People are never matched (a loan is the only way to put a thing with someone, 034).
- **Duplicates in one pass** (B-14): `process.cdist(rows, names, token_sort_ratio, score_cutoff=90)` against your live
  things, one call per preview. A duplicate defaults to **Same thing**, which adds what's new and is a no-op otherwise.
- **The CSV is for people and spreadsheets.** Paths with " / " for places and " › " for categories, tags joined with "; ",
  `likely_p` to two decimals, live things only, sorted by name. Formula-looking cells get a leading `'` (and an import
  strips it again), the standard defence against CSV injection.
- **Export is a pure read that proves itself.** `git bundle create --all` reads the repo; the bundle is then cloned into a
  temporary folder and `World` rebuilds a projection there, which gives the manifest's counts, the referenced photos (read
  from that clone, so they match the bundle's commit even if a write lands meanwhile) and `items.csv`. Nothing in `data/`
  is opened for writing: the live projection isn't touched and the world repo isn't reset. The archive is written to a
  temporary name and renamed at the end, so a failed export leaves nothing behind.
- **Restore never half-restores.** Every member is checked against a whitelist and the manifest's sha256 (a photo's file
  name is its own sha256) in a temporary folder before the target is touched. Then clone, photos, `World(dir)`, rebuild,
  compare. A failure after that removes what restore wrote, so the target is empty again.

## Deviations
Against the iteration-5 plan (plan-draft, slice 035):
- **The ADR is 0016, not 0012.** ADR-0012 is already "local-only host check and a write header" (040).
- **Export and restore live in `backup.py`,** not `bulk.py`: bulk add is a `World` mixin; export and restore are a CLI
  around a whole data folder and never run inside the server.
- **Undo extends 028** (the plan's preferred option) rather than archiving each new item with a PATCH (its default): one
  commit, one Undo, and History can take it back too.
- **The Add many panel is a wide `Dialog`, not a `Sheet`.** It is a bottom sheet below 640 px like every dialog, and a
  760 px modal on a desk, where the preview needs the width; a full-width bottom sheet or a 26 rem side sheet didn't fit it.
- **Rows are expanded in the preview.** "two extension leads" is two rows (each with `qty: 2`), so each can be named, placed
  or left out on its own.
- **CSV import also reads `aliases`, `home` and `seen_at`/`last_seen_at`,** so an exported file imports with its
  last-seen times, and `category_path`/`last_seen_place` read as `category`/`location`.
- **A Same thing row with a place logs the existing thing there.** You said where it is; dropping that would lose it.
- **Toast words use the place's phrase** ("Added 5 things → Shelf 2, Garage"), like every other add and move toast
  (`addedDone`, `bulkDone`), instead of "to Garage › Shelf 2".
- **`make export` has no `--out`:** the CLI's default is `~/lastseen-YYYYMMDD.tar.gz`, with "-2", "-3" when that file
  exists, so a second backup on the same day doesn't fail.
- **An `item: add` older than a day now says why it can't be undone** in History's detail ("Changes can be undone for a
  day"), like other everyday changes, because adds are undoable now. Edits, archives and other catalogue changes still
  aren't (`not_undoable`, no note).
- **SC-029-01's test now expects an add to be undoable** from History (it asserted the opposite). That is this slice's
  rule change, not a regression: catalogue edits are still not undoable.
- **Fixed a 034 test that failed before this slice started.** `test_people_with_open_loans_cant_be_deleted` compared HEAD
  across "borrowed a tent", which writes commits. It now checks that each refusal writes nothing on its own.
- **Apply errors carry `index`** (the row's position in the request) next to `line`, so the two copies of "two extension
  leads", which share a line, each get their own problem back in the preview.
- **A row has `note` next to `problem`.** A place or category a file names that lastseen can't match is a note (the row is
  added without a place, or with a suggested category), not a reason to refuse the batch; `problem` is for what can't be
  added as it is (no name, a price that isn't a number, a date it can't read).
- **Fixes from the independent check** (same iteration):
  - A size isn't a count: "12 inch ruler", "2x4 timber" and "4 way extension lead" were 12, 2 and 4 rows; a number
    followed by a unit word and more words, or "2x" followed by a digit, is now part of the name. "a pair of scissors" was
    two "Scissor" rows: "a pair of" is no longer a count, and "two pairs of socks" is Socks and Socks 2. A typed count over
    50 was cut to 50 silently; the first row now says so (SC-035-12).
  - `bulk_apply` crashed (500) on a row that isn't an object or a field that isn't text when called without the API's
    model (a future MCP or phone client); a true/false price became 1.00. These are row problems now (SC-035-04).
  - A CSV with headers and no rows previewed as "0 things to add"; it's a 422 that says so.
  - `lastseen export --out` inside the data folder is refused, so export never writes into `data/`; a test now checks
    that no file in `data/` is added, changed or touched by an export (SC-035-09).
  - `undo item` is in `worldrepo.KIND_BY_VERB` (it resolved to `catalogue` through the fallback before).
  - Tests: `git gc --auto`/maintenance detaches by default and repacked the seeded sample template while tests copied
    it (a flaky `shutil.Error` on missing pack files). `conftest.py` sets `gc.autoDetach=false` for test git processes.

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- The preview's **Add N things** and **Edit the list** stay at the bottom of the dialog on wide screens too (with 5 rows they were already below the fold; phones had the sticky row already).
