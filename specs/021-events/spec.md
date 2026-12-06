# 021: Events, one moment that moves many things

**Repo:** lastseen   **Status:** done (iteration 3). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 003 (sightings), 016 (quick log), 020 (commit history)

## Why
"Going to the office in the car" moves a wallet, keys, a charger and earbuds at once, and coming home moves them back. Logging each item separately is tedious, and it scatters one real moment across several commits. An event records it as **one commit**, with **one blob per object**, so the moment and its changes stay together.

## Model
`events/YYYY/MM/DD.jsonl` (append-only):
```
{id, title, kind: trip|sport|errand|tidy|other, at, recorded_at, place, moves: [{item, from, to, sighting}],
 photo, note, source: manual|photo|routine|typed|return, routine, returns}
```
One event = one commit that:
1. appends the event record;
2. appends one sighting per object, each with `event: <id>` (source `placed`, or `photo` when there's a photo);
3. rewrites each moved `items/<id>.yaml`, whose `last_seen` gets `event: <id>`, so each object gets its own new blob;
4. has the message `event: <title> (n items)`, one body line per move, and the trailers `Kind: event`, `Event: <id>`, `Items:`.

Other rules:
- **`from`** is where the item was last seen at or before `at`, so a back-dated event or an old photo moves things from where they were then. Same-second ties go to the later record.
- **Routines** (`routines.yaml`) are `{id, name, kind, place, items: [{item, to|null}], notes}`. Running one creates an event with `source: routine`.
- **The way back** is `return_event`: every move whose item is still where the event put it (its `last_seen.event` is this event), and whose `from` differs from `to`, goes back to `from`. It's a new event "Back from …" with `returns: <id>`. Items that moved since are reported as skipped. A way back can't itself be brought back.
- **From a photo:**
  - The photo is stored EXIF-free, as everywhere else.
  - Its capture time (`DateTimeOriginal`, with `OffsetTimeOriginal` if present) is read before stripping and becomes the event time.
  - Suggestions are plain counts: routines run on the same weekday within 2 hours, and the things that move most often.
  - Nothing looks inside the photo: recognising objects is spec 009.
- **Typed** (quick log, 016):
  - "going to the gym" runs the matching routine;
  - "off to the office by car with wallet and house keys" is an event to Office;
  - "back home" or "back from the gym" brings back the latest event that can be brought back.

## API
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/events?limit=` | | newest first, each with `moves[].still_there`, `can_return`, `returned_by`, `routine_name` |
| POST | `/api/events` | `{title, kind?, at?, place?, items? \| moves?: [{item, to?}], photo?, note?, save_routine?}` | 201 the event + `commit` (+ `routine_created`) |
| POST | `/api/events/photo` | multipart `file` | 201 `{photo, taken_at, suggestions}` |
| GET | `/api/events/suggest?at=` | | `{routines: [{id, name, usual}], items}` |
| GET | `/api/events/{id}` | | the event plus each move's `blob` and the `commit_view` |
| POST | `/api/events/{id}/return` | `{at?, note?}` | 201 the way-back event + `skipped`; 409 `already_returned` / `is_a_return` / `nothing_to_return` |
| GET/POST/PATCH/DELETE | `/api/routines[/{id}]` | `{name, kind?, place?, items: [{item, to?}], notes?}` | views with `rows[].already_there`, `runs`, `last_run` |
| POST | `/api/routines/{id}/run` | `{at?, note?, photo?, skip?: [item]}` | 201 the event |

## Scenarios

### SC-021-01 An event is one commit with a blob per object
Then  "Office by car" moving 3 items changes exactly their 3 item files plus one events file and one sightings file, in one commit
And   each item gets its own new blob whose `last_seen.event` is the event; the message has one body line per move and an `Event:` trailer that `git log --grep` finds

### SC-021-02 Validation
Then  an empty title, no items, "home", no destination, an unknown item (404), an unknown kind, or a time 2 hours ahead are rejected, and nothing is committed
And   an item listed twice moves once

### SC-021-03 The way back
Then  bringing back moves the wallet and keys back to their own earlier places and skips the laptop (moved since)
And   a second try is 409 `already_returned`, bringing back a way back is 409 `is_a_return`, an event whose things all moved since is 409 `nothing_to_return`, and an event that moved something to where it already was can't be brought back

### SC-021-04 Routines
Then  a routine is a commit "routine: add Office by car (2 items)"; running it with one item skipped makes an event with `source: routine`; edit and delete work; a routine with no place for an item is rejected

### SC-021-05 An event from a photo takes its time and drops its metadata
Given a JPEG taken at 2026:09:28 07:45:00 +05:30 with GPS
Then  the draft says `taken_at: 2026-09-28T07:45:00+05:30`, and the stored photo has no EXIF
And   the event's sighting has `source: photo`, the photo's sha, and that time. Back-dated before any sighting, its move has `from: null`, and the newer sighting stays the item's last seen
And   the API returns 201 with routine suggestions, and 415 for something that isn't a photo

### SC-021-06 Typed events
Then  "going to the gym" matches the Gym routine; "off to the office with wallet and house keys" goes to Office (since spec 032 it keeps the Office by car routine and adds what "with" names); applying makes a typed event titled "Going to the gym"; "back from the gym" brings that back; "went to the moon with wallet" asks where
And   POST /api/quick "off to tennis" applies, and the event detail names the routine and each move's blob

### SC-021-07 Events survive a rebuild and name their blobs
Then  each move's `blob` equals `git rev-parse <commit>:items/<id>.yaml`, and rebuild reproduces events and routines

### SC-021-08 Suggestions rank the routine you usually run now
Given Gym run twice on the same weekday at 18:00
Then  at 18:30 on that weekday Gym comes first with `usual: 2`, and the wallet tops the item suggestions

### SC-021-09 Events page (manual)
The Events page has three parts:
- **Routines:** cards with "Run now" and "Delete"; rows already in place are ticked.
- **Composer:** title, kind, when, destination, "start from" a routine or a photo, a filterable checklist with per-item destinations (picked items first) and "Also save as a routine".
- **Timeline:** grouped by day, with the moves, the commit link, the blob count, "Bring back N", and "brought back" / "way back" marks.

The Today page also shows a row of routine buttons. It works at 375 px.

## Non-goals
- Recognising objects in an event photo (009) or reading where it was taken (GPS is always stripped).
- Scheduled events ("every weekday at 8"). That's docpilot's recurrence (ADR-0006) territory, if ever.
