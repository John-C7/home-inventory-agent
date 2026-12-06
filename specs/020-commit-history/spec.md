# 020: Commit history you can read

**Repo:** lastseen   **Status:** done (iteration 3). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 003 (git world repo)

## Why
Every change was already a commit, but the History page was a flat list of subjects, and an item's versions only covered its own file. You want to browse the history: what kind of change, which objects, what each commit did to each of them, and where everything was at a point in time.

## Commit messages
```
event: Office by car (5 items)

- MacBook charger: Room 1 / Desk / Desk top → Office
- Wallet: Hall / Entry table / Key bowl → Bag

Kind: event
Event: e_20260929T082500_3fa2c1
Items: macbook-charger, wallet
```
- **Subject:** `<verb>: <what>`, as before.
- **Body:** one line per object, when there is more than one object, or for any event.
- **Trailers:**
  - `Kind`, always present. One of move, event, use, wear, laundry, check, catalogue, plan, scan, system.
  - `Event`, when the commit is an event.
  - `Items`, every item the commit touched: its file, or a log record naming it.
- `git log --format='%h %(trailers:key=Kind,valueonly) %s'` works in a plain terminal.
- Older commits have no trailers, so their kind comes from the subject's verb.

## The commit index
`commits` table in the projection: sha, a running number (`ord`), time, local day, kind, subject, body, event, items, places (from sighting and move records), files.
- It's written on every commit, through `WorldRepo.on_commit`.
- `rebuild()` recreates it from one `git log -p` pass.
- A `schema` meta key forces one rebuild when the projection gains a table, so old databases fill in their index.

## API
| Method | Path | Returns |
|---|---|---|
| GET | `/api/commits?kind=a,b&item=&place=&event=&q=&day=YYYY-MM-DD&before=<ord>&limit=` | `{commits, next, counts (per kind), kinds}`, newest first; each row has `item_names`, `place_names`, `event_title` |
| GET | `/api/commits/activity?days=30` | `{days, total, by_kind}` |
| GET | `/api/commits/{sha}` | the row plus `parent`, `event_detail` and `changes` (per object; see below) |
| GET | `/api/commits/{sha}/world` | `{commit, items: [{item, then, now, moved_since, blob}], moved_since, total}` |
| GET | `/api/history` | unchanged (iteration 1 shape) |

What each kind of change in `changes` reports:
- **`item`** (`items/<id>.yaml`): `change` is created, moved, seen_again, edited, archived or deleted. It also carries `from` → `to`, the changed `fields`, and `blob_before` → `blob_after`.
- **`log`** (appended JSONL): the number of lines added, plus a readable line per record.
- **`list`** (`locations`, `categories`, `outfits`, `lists`, `routines`): entries added, removed and changed, each with the fields that changed.
- **`scan`**: photos added, removed or placed.

## Scenarios

### SC-020-01 Commit messages have a body per object and trailers
Then  a two-item move reads "moved 2 items → Bag", with body lines "- Wallet: Room 1 / Desk / Top shelf → Bag" and "- House keys: never seen → Bag", and trailers `Kind: move`, `Items: house-keys, wallet`
And   `git log --format=%(trailers:key=Kind,valueonly)` lists the kinds

### SC-020-02 The commit index covers every commit and rebuilds
Then  the index lists exactly `git rev-list HEAD`, newest first; a use commit names its items from the records it appended; an event commit names its event
And   rebuild reproduces it, an iteration-1 commit without trailers gets its kind from the verb, and an old database (older schema) rebuilds itself on open

### SC-020-03 History filters and pages
Then  filtering by item, kind, place, text and day each returns only matching commits, and two pages of 20 match `git rev-list -n40` exactly
And   the API rejects an unknown kind (422) and 404s an unknown or malformed sha

### SC-020-04 One commit, per object
Then  an event commit lists each item as `moved` with its from/to phrases and with `blob_before`/`blob_after` equal to `git rev-parse <sha>^:items/<id>.yaml` / `<sha>:items/<id>.yaml`, plus the sightings and events log lines
And   an item edit reports `fields: [brand]`, and a plan commit reports the room as changed in `geometry`

### SC-020-05 Time travel
Then  `world_at(<sha>)` shows where each item was right after that commit, where it is now, and `moved_since`, with moved items first

### SC-020-06 Activity
Then  30 days of counts per day and per kind add up to the commits in that window

### SC-020-07 Item versions name the event that moved them
Then  the newest version of an item moved by an event has `kind: event` and the event's title

### SC-020-08 History page (manual)
The page shows:
- an activity strip: square-root bar heights, a dot on event days, click a day to filter;
- kind chips with counts, an item picker and message search;
- commits grouped by day.

Opening a commit shows its body and one card per object, each with blob ids and a diff toggle. "Where was everything then?" opens a then/now table, and `#/history?commit=<sha>` opens a commit directly. It works at 375 px.

## Non-goals
- Reverting a commit from the UI: the logs are append-only, so a revert would break the projection's invariants. Events have their own undo, "Bring back" (021).
- Several authors. Every commit is by `lastseen` until 013 (gatehouse login) gives each member an identity.
