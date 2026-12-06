# 035: Bulk add, CSV import and export, and a backup you can restore

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T8)   **Date:** 2026-10-03
**Depends on:** 001 (catalogue, category suggestions), 002 (places), 003 (sightings, git history), 020 (commit index),
027 (components, toasts with Undo), 028 (Undo, the diary), 029 (add-and-place in one commit, place pickers),
034 (homes), 040 (B-10 non-Latin ids, B-13 at most 200 at once, B-14 suggestions and duplicates in one pass)

## Why
Getting started is the hardest part of a home inventory. Today a new thing is one form and one commit, and the quick log
refuses names it doesn't know, so your first hour is filling in forms. "I'm standing in the garage. I want to say 'drill,
spirit level, allen keys, two extension leads' and have five things exist, on shelf 2, in one go. I want my spreadsheet in,
and everything out as CSV."

There is also no way out. The planned remote backup pushes the world repo, but photos live in `data/blobs`, outside git, so a
restore from it loses every photo, and nobody has ever tried a restore. "Give me one file I can keep on a USB stick that
restores my whole lastseen on a new machine, and prove it works."

## What you get
**Add many.** Items has **Add many**. You type or dictate a list ("drill, spirit level, allen keys, two extension leads"), say
where they all are if you like (**They're all in…**), or pick a CSV file. **Preview** shows one editable row per thing:
- its name, its category (with a **suggested** pill when lastseen guessed it), and its place;
- "two extension leads" is two rows, **Extension lead** and **Extension lead 2**;
- a thing that looks like one you already have says so ("Looks like Spirit level, which you have"), with **Same thing**,
  **New thing** and **Leave out**. **Same thing** adds the row's other names and tags to the one you have, and logs it at
  the row's place, so nothing is created twice by accident;
- a row lastseen can't take says why, next to it.

**Add 5 things** writes one commit, `item: add 5 items @ Garage / Shelf 2`, with a body line per thing, and the toast says
"Added 5 things → Shelf 2, Garage · Undo". Undo (here or in History, for a day) archives the new things, takes back their
sightings and removes the other names a **Same thing** row added, in one commit. Undoing a single **Add item** works the
same way from History.

**CSV in.** Headers are matched without caring about case, spaces or underscores. lastseen's own headers are `name, brand,
model, category, location, tags, aliases, price, currency, purchase_date, notes, home, seen_at`, and the export's headers
(`category_path`, `last_seen_place`, `last_seen_at`) read back in, so an exported file imports as it is. A Homebox export
works too: `Name`, `Location`, `Labels` (tags), `Purchase Price`, `Manufacturer`, `Model Number`, `Description`, `Notes`,
`Quantity`, `Purchase Date`. A category is matched by id, path ("Tools" or "Electronics › Audio") or name, and otherwise
suggested. A place is matched by id, by its path ("Garage / Shelf 2"), or by its name or phrase when that's at least a 90%
match and not ambiguous; otherwise the row says so and stays unplaced. Columns lastseen doesn't use are named in a warning.
Commas, semicolons and tabs all work as separators.

**CSV out.** Items has **Export CSV**: `lastseen-items-YYYYMMDD.csv` with one row per thing you have (archived ones are left
out) and the columns `id, name, brand, model, category_path, home, last_seen_place, last_seen_at, likely_place, likely_p,
price, currency, purchase_date, tags, commit` (`commit` is the short id of the item's version, so a row leads back to git). A
cell that starts with `=`, `+`, `-` or `@` is written with a leading `'`, so a spreadsheet shows it instead of running it.
Exporting writes nothing.

**A backup you can restore.** `make export` writes `~/lastseen-YYYYMMDD.tar.gz` (stdlib `tarfile`, no new dependency):
- `world.bundle`: the whole world repo (`git bundle create --all`);
- `blobs/`: only the photos something refers to (items, sightings, events and room photos);
- `items.csv`: the CSV above;
- `MANIFEST.json`: the commit it was made at, the counts of every table, the photos, and the sha256 of each part.

Export checks itself before it finishes: it clones the bundle into a temporary folder, rebuilds a projection from it and
counts. A photo that something refers to but that's missing fails the export, naming it.
`lastseen restore <archive> --into <dir>` refuses a folder that isn't empty, checks every sha256, clones the bundle, copies
the photos, rebuilds the projection and compares the commit and every count with the manifest. Any difference stops it
with a sentence and a non-zero exit, and leaves the folder empty. Settings (`data/config`), Google imports (`data/imports`),
derived maps (`data/maps`) and models are never in an archive (ADR-0009; maps are rebuilt from photos). The browser never
writes an archive: Settings › **Back up…** shows the two commands.

**An empty home** (Find, nothing tracked yet) offers **Add many things at once** and **Import a CSV** next to the sample home.

## Data
No new keys, files or tables, so `SCHEMA_VERSION` stays 7. A bulk add is an ordinary `item: add` commit (kind `catalogue`):
item files, sighting lines and, for **Same thing** rows, the edited item files, written together through
`_write_sightings(…, new_items=, patches=)`.

## API
| Call | What |
|---|---|
| `POST /api/items/bulk/preview` | `{text?, csv?, location?}` → `{rows, warnings, source, total}`. Writes nothing. A row: `{line, name, brand, model, color, category, category_suggested, score, location, location_text, home, qty, copy, tags, aliases, price, currency, purchase_date, notes, seen_at, duplicate_of, duplicate_name, action, problem, note}`: `problem` blocks the row (fix it or leave it out), `note` is something lastseen couldn't match (a place, a category) and doesn't. At most 200 rows; more is a warning. A `location` that isn't a place you can put things is 404/422 |
| `POST /api/items/bulk/apply` | `{rows: [{…row, action: "new" \| "skip" \| "merge"}]}` (1–200) → 201 `{commit, added, merged, skipped, items, place, done}`. Every row is checked first; any bad row is 422 `validation_error` with `detail` "Row 7: …" and `rows: [{line, index, problem}]` (`index`: the row's position in the request), and nothing is written |
| `GET /api/export/items.csv` | `text/csv` with `Content-Disposition: attachment; filename="lastseen-items-YYYYMMDD.csv"`, starting with a byte-order mark so Excel reads it as UTF-8. A pure read |
| `POST /api/commits/{sha}/undo` | now also takes back an `item: add` commit for a day (above) |
| CLI | `lastseen export [--out PATH]`, `lastseen restore ARCHIVE --into DIR`; `make export`, `make restore ARCHIVE=… INTO=…` |

## Scenarios

### SC-035-01 Bulk preview writes nothing
Given the text "drill, spirit level, allen keys, two extension leads" and the place Garage › Shelf 2
When  `POST /api/items/bulk/preview`
Then  5 rows come back: Drill, Spirit level, Allen keys, Extension lead and Extension lead 2, each at Shelf 2 with a category
      (Drill and Allen keys suggested as Tools), and HEAD is unchanged

### SC-035-02 Bulk apply is one commit
Given those 5 rows
When  `POST /api/items/bulk/apply`
Then  exactly one new commit `item: add 5 items @ Garage / Shelf 2` (kind `catalogue`) adds 5 `items/*.yaml` files and 5
      sighting lines at Shelf 2, with a body line per thing; and `World.rebuild()` reproduces `Store.snapshot()`

### SC-035-03 Duplicates are flagged, not silently created
Given a thing called "Spirit level"
When  previewing "spirit level"
Then  the row has `duplicate_of` "spirit-level" and `action` "merge"; applying it with "merge" and a tag creates no item and
      adds the tag (and logs it at the row's place); applying it with "skip" writes nothing for it, and a batch of only skips
      is 422

### SC-035-04 A bad row rejects the batch
Given a CSV whose row 7 (the header is row 1) has the price "abc"
When  apply runs with its rows
Then  it's 422 with `detail` starting "Row 7:", `rows` lists line 7 with the problem, and HEAD is unchanged; the preview of the
      same file already marks row 7 with that problem. A row that isn't an object, a field that isn't text, or a price
      that is true or false is a row problem too, never a crash

### SC-035-05 Homebox headers import
Given a CSV with the headers Name, Location, Labels, Purchase Price, Manufacturer and Quantity
When  previewed
Then  the rows map to name, location, tags, price and brand, a Quantity of 2 is two rows, and columns lastseen doesn't use are
      named in a warning

### SC-035-06 CSV round trip
Given the sample home
When  its items.csv is exported and imported into an empty world that has the same places
Then  the set of (name, category path, last seen place) is the same, and so are the last-seen times

### SC-035-07 Export then restore reproduces the world
Given a world with sightings, photos (on an item and a sighting) and an undo, plus a photo nothing refers to
When  `lastseen export` then `lastseen restore` into a temporary folder
Then  HEAD matches the manifest, the restored `Store.snapshot()` equals the original's, every referenced photo exists, and the
      photo nothing refers to isn't in the archive

### SC-035-08 Export and restore fail loudly
Given a referenced photo deleted from `data/blobs`
Then  export exits non-zero, naming the photo's sha, and writes no archive
Given an archive with one byte of `world.bundle` changed
Then  restore exits non-zero with a sha256 mismatch and leaves the target folder empty; a folder that isn't empty is refused
      before anything is read, and an archive with a file it doesn't expect is refused

### SC-035-09 Exports never contain local-only data
Given `data/config/settings.yaml`, `data/imports/` and `data/maps/` present
When  exporting
Then  the archive holds only `MANIFEST.json`, `world.bundle`, `items.csv` and `blobs/…`, none of those paths; no file in
      `data/` is added, changed or touched, and an `--out` inside `data/` is refused

### SC-035-10 Add many from a phone (manual)
At 375 px on Items › **Add many**, type five things and pick one place: **Preview** shows 5 editable rows without sideways
scrolling, **Add 5 things** adds them, and the toast has Undo, which archives them. Keyboard only: Tab reaches every control,
Esc closes the sheet and the focus goes back to **Add many**. It reads well in light and dark.

### SC-035-11 Undo a bulk add
Given a bulk add of 3 new things (2 placed) and one **Same thing** row that added the other name "level"
When  `POST /api/commits/{sha}/undo`
Then  one commit `undo item: add 3 items @ …` archives the 3 new things, retracts their 2 sightings and removes "level" from the
      existing thing; History says "You undid: added …"; a second undo is 409 `already_undone`; a single `item: add` undoes the
      same way; and `rebuild()` still reproduces `snapshot()`

### SC-035-12 Typed lists in your words
Then  "2x HDMI cables", "3 batteries", "three torches", "a tape measure", "my drill" and "boxes x2" read as 2 HDMI cable rows,
      3 Battery rows, 3 Torch rows, Tape measure, Drill and 2 Box rows; new lines split like commas; "drill and spirit level on
      shelf 2" with no place picked finds Shelf 2; a name lastseen can't take (more than 80 characters) is a row problem.
      A size isn't a count ("12 inch ruler", "2x4 timber", "4 way extension lead" are one thing each), "a pair of scissors"
      is one Scissors and "two pairs of socks" is Socks and Socks 2, and "100 envelopes" makes 50 rows with a note

### SC-035-13 Export is a pure read and safe in a spreadsheet
Given a thing named "=SUM(A1)" and the sample home
When  `GET /api/export/items.csv`
Then  HEAD is unchanged, the header is the documented columns in order, every live thing is one row with its short commit,
      and the formula cell is written "'=SUM(A1)"; importing that file reads the name back as "=SUM(A1)"

### SC-035-14 At most 200 at once
Then  a preview of 201 things returns 200 rows and a warning, and applying 201 rows is 422 with HEAD unchanged

### SC-035-15 The words after a bulk add
Then  the web's words read "Added Drill, Spirit level and Allen keys → Shelf 2, Garage", "Added 5 things → Shelf 2, Garage",
      "Added 5 things in 3 places", "Added 5 things" and "…; Spirit level was already there"; the preview's summary counts new,
      same and left-out rows, and an apply error's rows land on the right preview rows

### SC-035-16 Back up and an empty home (manual)
Settings › **Back up…** shows `make export` and the restore command with copy buttons and says what's in an archive and what
isn't. Find with nothing tracked offers **Add many things at once** and **Import a CSV**; the second opens the sheet at the
file picker.
