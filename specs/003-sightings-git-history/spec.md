# 003: Sightings and the git-versioned world repo

**Repo:** lastseen   **Status:** done (iteration 1)   **Date:** 2026-09-30

## Why
"Where is it now?" depends on "where has it been?". Every change to the world is a **git commit** in a private data repo. Each item's location history is then the git history of one file: every version has a commit id and a blob id, diffs are readable, and nothing is ever lost. A SQLite **projection** answers queries quickly and can always be rebuilt from git. That's event sourcing with tools you already know.

## World repo layout (`data/world/`, private, never committed to the code repo)
```
world/
├── README.md                 # what this repo is (generated)
├── categories.yaml           # 001
├── locations.yaml            # 002
├── items/<item-id>.yaml      # 001 metadata + last_seen block
├── sightings/YYYY/MM/DD.jsonl
└── checks/YYYY/MM/DD.jsonl   # "looked here, not there" (005)
```
- YAML is written with a fixed key order, block style and no aliases, so diffs stay one-fact-per-line.
- JSONL is append-only, one record per line, with keys sorted. The file is chosen by the **local date of `seen_at`** (or `checked_at`).
- The commit identity is `lastseen <lastseen@localhost>`. The commit date is when the change was recorded.

### Sighting record
```json
{"confidence":1.0,"id":"s_20261001T214000_7f3a","item":"steve-madden-watch","location":"room-1-desk-top-shelf",
 "note":"","photo":null,"recorded_at":"2026-10-01T21:41:12+01:00","seen_at":"2026-10-01T21:40:00+01:00","source":"manual"}
```
`source` ∈ `manual` (I saw it), `placed` (I put it there), `photo` (confirmed from a photo), `detector` (spec 009, `confidence` < 1).

### Item `last_seen` block (in `items/<id>.yaml`)
```yaml
last_seen:
  location: room-1-desk-top-shelf
  at: '2026-10-01T21:40:00+01:00'
  source: manual
  confidence: 1.0
  sighting: s_20261001T214000_7f3a
  photo: null
```
`last_seen` always holds the sighting with the **latest `seen_at`**. A backdated sighting never overwrites a newer one.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| POST | `/api/sightings` | `{item, location, seen_at?, source?, confidence?, note?, photo?}` | 201 `{sighting, commit, blob}` | 404 item/location, 422 |
| POST | `/api/sightings/bulk` | `{items:[…], location, note?, source?}` | 201 `{count, commit}`. **One commit** for all | 404, 422 |
| GET | `/api/items/{id}/sightings` | – | 200 newest first, each with `commit` | 404 |
| POST | `/api/checks` | `{item, location, checked_at?}` | 201 `{check, commit}` | 404 |
| GET | `/api/items/{id}/versions` | – | 200 `[{commit, short, blob, committed_at, message, change, last_seen, phrase}]` newest first | 404 |
| GET | `/api/versions/{commit}/diff?path=items/<id>.yaml` | – | 200 `{commit, path, diff}` (unified diff; for a root commit, the full file as additions) | 404 |
| GET | `/api/history?limit=50` | – | 200 `[{commit, short, committed_at, message, files}]` | |
| POST | `/api/photos` | multipart `file` | 201 `{sha, url, width, height, bytes}` | 413, 415 |
| GET | `/api/photos/{sha}` | – | 200 image/jpeg | 404 |
| POST | `/api/admin/rebuild` | – | 200 `{items, sightings, checks, head}` | |

`change` for a version is one of `created`, `moved` (the location differs from the previous version), `seen_again` (same location, newer time), `edited` (metadata only).

## Scenarios

### SC-003-01 A sighting is one commit
When  I POST a sighting of the watch at `room-1-desk-top-shelf`
Then  exactly one new commit exists, touching `sightings/YYYY/MM/DD.jsonl` and `items/steve-madden-watch.yaml`
And   the response's `commit` is that commit's full sha and `blob` = `git rev-parse <commit>:items/steve-madden-watch.yaml`
And   the message is `seen: Steve Madden watch @ Room 1 / Desk / Top shelf`

### SC-003-02 Versions show where the item was
Given the watch was created, then seen at the nightstand, then the nightstand again, then the desk top shelf
When  I GET its versions
Then  I get 4 versions newest first with changes `moved`, `seen_again`, `moved`, `created`
And   each has a 40-char `commit`, a 40-char `blob` and the `phrase` of the location at that version (null for `created`)

### SC-003-03 Backdated sightings don't regress last seen
Given last_seen is 1 Oct 21:40
When  I record a sighting at 30 Sep 08:00 somewhere else
Then  the item file doesn't change and the commit touches only the JSONL file
And   the sighting still appears in `/api/items/{id}/sightings`

### SC-003-04 Diff for a version
When  I GET `/api/versions/<commit>/diff?path=items/steve-madden-watch.yaml` for the move to the desk
Then  the diff contains `-  location: room-1-nightstand-top` and `+  location: room-1-desk-top-shelf`

### SC-003-05 The projection rebuilds from git exactly
Given a world with items, sightings and checks
When  I delete `data/lastseen.db` and POST `/api/admin/rebuild` (or restart)
Then  every item's last seen, every sighting's `commit`, and every count matches the pre-rebuild state

### SC-003-06 Bulk move is one commit
When  I bulk-move 3 items to "Bag"
Then  one commit touches 3 item files and one JSONL file, with message `moved 3 items → Bag`

### SC-003-07 Photos are private and content-addressed
When  I upload a JPEG that contains GPS EXIF
Then  the stored file has no EXIF, lives at `data/blobs/<sha[:2]>/<sha>.jpg`, and `sha` = sha256 of the stored bytes
And   uploading the same file again returns the same `sha`
And   a text file returns 415 and a file over 20 MB returns 413

### SC-003-08 "Not there" checks are versioned too
When  I POST a check for the AirPods at "Bag"
Then  a commit appends it to `checks/…jsonl` with message `checked: AirPods Pro not at Bag`

### SC-003-09 Git first, projection second
Given the git commit fails (e.g. the repo is locked)
When  I POST a sighting
Then  the response is 503 `world_write_failed` and the projection is unchanged

### SC-003-10 "Before" collapses repeated places
Given sightings in order A, A, B, A (oldest → newest)
Then  the item's `previous` list is `[B, A]` (runs before the current one, newest first), each with its first and last `seen_at` and the `commit` of its last sighting

## Non-goals
- Multiple writers or a remote for the world repo (the service is the only writer. Pushing to a private remote comes later).
- Storing images in git: blobs live outside, referenced by sha.
