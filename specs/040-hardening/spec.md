# 040: Hardening: concurrency, validation, schema rebuild, local-only access, plan fixes

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* are checked by hand   **Date:** 2026-10-01
**Depends on:** 001–003 (catalogue, places, sightings), 014 (floor plan), 015 (photo map), 016–018 (uses, wardrobe, lists), 021 (events), 023 (place view)

## Why
lastseen is only useful if what it says is true. An audit of iteration 4 found ways it could quietly
lose or bend the truth:
- two quick taps in a row could undo each other (an edit lost, or an archived thing coming back);
- a typo in a form field ("abc" as a percentage) was saved, and then the item pages stopped loading;
- a bad date gave a plain-text crash instead of a sentence you can act on;
- a check-off dated next week, or a wash in the future, was accepted;
- if the app stopped half-way through saving, the next save quietly took the half-written file with it;
- "Also save as a routine" could save the event and then fail, so trying again recorded the trip twice;
- "Bring back" broke on an archived thing, and accepted a way back dated before the trip;
- deleting a place that a routine, a list, a photo or an archived thing still used left them pointing at nothing;
- a thing called "ключи", "钥匙" or "चाबी" got the id `x`, and the next one `x-2`, and search couldn't find them;
- after an upgrade that adds a column, the old database kept its old tables and the app broke;
- any web page you visited could send a write to lastseen (a body-less POST or a photo upload needs no
  permission), and a page using DNS rebinding could read your whole inventory;
- "Move" had no limit on how many things you could move at once;
- Organise compared every thing with every other thing, and the place view asked the locator about every
  thing in the house, so both slowed down as the home filled up;
- a suggested room was drawn on top of rooms you had already drawn, two rooms could overlap without a
  word, furniture in a suggested room couldn't be saved, and drawing a suggested room left its photos behind.

## What changes (B-01 to B-20)
| Fix | What you notice |
|---|---|
| **B-12 schema rebuild** | When a new version adds a table *or a column*, the projection is dropped and rebuilt from git once, on start. |
| **B-01 no lost updates** | Every item write reads the item *inside* the write lock, so a note edit and a sighting at the same moment both land. |
| **B-02 no lost creates** | Categories, places, the plan, outfits, lists and routines are read, changed and written under one lock (`World._mutate_list`). |
| **B-03 checked edits** | PATCH bodies have typed models with bounds; the service repeats the bounds for the CLI. Out-of-range values are `422` and nothing is committed. |
| **B-04 clear errors** | A bad date is `422 validation_error` naming the field and an example. Unknown routes are `404 not_found`, wrong methods `405 method_not_allowed`, and anything unexpected is `500 internal` with "Something went wrong; nothing was changed." The web client copes with a non-JSON error body. |
| **B-05 no future logs** | Checks and washes can't be more than 5 minutes in the future, and "not at Home" is too vague, like a sighting at Home. |
| **B-06 crash recovery** | On start, anything left uncommitted in the world repo is copied to `data/recovered/<time>/` and the tree is reset to HEAD, so the next commit only holds its own change. |
| **B-07 event + routine in one commit** | "Also save as a routine" checks the routine first, then writes the event and `routines.yaml` in the same commit. A long title is cut to 60 characters for the routine's name. |
| **B-08 bring back** | Archived things are skipped (and named), and the way back can't be dated before the trip. Typing "back home" previews exactly what will move. |
| **B-09 deleting places** | A place used by photos, routines, lists or archived things can't be deleted; the error lists what uses it. A thing last seen in a place that is gone says "place deleted" instead of failing. |
| **B-10 any script** | Search folds accents but keeps other letters, so "ключи" finds ключи. Ids stay ASCII (they are file names in git): a name with no Latin letters gets `<kind>-<6 hex>` from a hash of the name. |
| **B-11 local only** | lastseen answers only on `127.0.0.1`, `localhost` and `[::1]` (any port), plus the names in `LASTSEEN_ALLOWED_HOSTS` (for the tailnet name of 026). Any other `Host` is `400 bad_host`. A write (anything but GET/HEAD/OPTIONS) needs the header `X-Lastseen: 1`, which a page on another site can't send without asking first; an `Origin` from another site is refused too. Both are `403 forbidden_origin`. The dashboard sends the header on every request. |
| **B-13 move at most 200** | Moving more than 200 things in one go is `422`, from the API and from the service. |
| **B-14 faster Organise** | Possible duplicates are found with one vectorised comparison (`rapidfuzz.process.cdist`) instead of a pair-by-pair loop, and category paths and keywords are prepared once per call. Same answers. |
| **B-15 faster place view** | "Probably here" scores only things ever seen in the place (or every thing, for Elsewhere). Same answers. |
| **B-16 less git work** | A sighting reuses the item blob its commit already resolved, and the commit count on the dashboard is `git rev-list --count` instead of listing every sha. |
| **B-17 suggestions beside, not on top** | Suggested rooms start in a row below the rooms you drew, so they never cover one. The plan draws suggested rooms first and paler. |
| **B-18 overlap warning** | Saving a room that overlaps another (by more than 5 cm both ways) still saves, for L-shaped layouts, and the answer lists `warnings` naming both rooms and the shared area. The plan shows it. |
| **B-19 furniture in a suggested room** | Saving furniture you moved inside a still-suggested room saves the room's suggested box too, in the same commit. A refused save selects the place it names and flashes its outline. |
| **B-20 photos move with a suggested room** | Drawing a suggested room somewhere else moves its photo positions with it (from the suggested box). A photo can only be placed in a drawn room: otherwise `409 room_not_drawn`, "Draw Study on the plan first, or press Keep suggested layout." |

## Scenarios

### SC-040-01 An old projection missing a column is rebuilt on start
Given a database from an older schema version ("2") whose `items` table lacks a column the current schema has
When  the world opens with the current `SCHEMA_VERSION`
Then  every projection table is recreated with the current columns, the rebuild matches `Store.snapshot()` of a fresh rebuild, and `schema` is the current version

### SC-040-02 A sighting and an edit at the same moment both land
Given an item
When  one thread logs 25 sightings while another makes 25 note edits
Then  the item's notes are the last edit, its `last_seen.sighting` is the newest sighting, the projection matches git, and archiving it during the run is never undone by a later sighting

### SC-040-03 Places created at the same moment all land
When  8 threads each create a room at once (and 8 more each create a category; the photo case went with the photo map, spec 048)
Then  all 8 rooms, all 8 categories and all 6 photos exist, in git and after a reopen

### SC-040-04 Out-of-range category and place edits are refused before they're saved
When  I PATCH a category with `search_recall` "abc", 2.5 or -0.1, or `stickiness_hours` 0 or 9000, or a place with `search_cost_s` 0, 1.5 or "fast"
Then  each answers `422 validation_error` with the field named, HEAD is unchanged, and the item pages still load
And   the service refuses the same values when called directly (the CLI path)

### SC-040-05 Item, list and outfit edits are typed too
When  I PATCH an item with `tags` "keys" (not a list) or `importance` "urgent", a list with `items` 5, or an outfit with `seasons` "summer"
Then  each answers `422 validation_error` and HEAD is unchanged, while a valid partial edit (only `notes`) still works

### SC-040-06 A malformed time is a clear 422
When  I log a sighting with `seen_at` "yesterday", a check with `checked_at` "soon", a use with `used_at` "2026-13-40", a wash with `washed_at` "x", or an event with `at` "noon"
Then  each answers `422 validation_error` whose detail names the field and shows an example like 2026-10-01T08:15, and HEAD is unchanged

### SC-040-07 Unknown routes and crashes answer in the error shape
When  I GET `/api/nope`, send DELETE to `/api/summary`, or hit an endpoint that raises an unexpected error
Then  the bodies are `{"error": "not_found"}`, `{"error": "method_not_allowed"}` and `{"error": "internal", "detail": "Something went wrong; nothing was changed."}` with status 404, 405 and 500

### SC-040-08 Checks and washes can't be in the future; "not at Home" is too vague
When  I record a check an hour from now, a wash an hour from now, or a check at `home`
Then  the first two are `422 validation_error` ("… can't be in the future."), the third is `422 too_vague`, and nothing is committed

### SC-040-09 A half-finished save is set aside on start
Given a stray line appended to a sightings file and a stray untracked item file, with no commit
When  the world opens again
Then  the tree is clean, both files are copied under `data/recovered/<time>/`, the projection doesn't contain the stray sighting, and the next commit touches only its own files
And   a tracked file of the owner's outside the world's own files keeps its uncommitted edit

### SC-040-10 Saving an event as a routine is one commit
When  I record an event titled with 63 characters and "Also save as a routine"
Then  the answer is 201 with `routine_created`, there is exactly one new commit, it writes the event and `routines.yaml`, and the routine's name is the first 60 characters
And   when the event is refused (dated tomorrow), no routine is saved either and nothing is committed

### SC-040-11 Bringing things back skips archived things
Given an event that moved two things, one of which was archived since
When  I bring them back
Then  the other one goes back (201), the archived one is listed in `skipped`, and the event view's `can_return` ignores archived things

### SC-040-12 The way back can't be before the trip
Given an event an hour ago
When  I bring things back with `at` three hours ago
Then  it answers `422 validation_error` "The way back can't be before the trip." and HEAD is unchanged

### SC-040-13 A place still in use can't be deleted
When  I delete a place that a routine moves things to, a list's target, or the place where an archived thing was last seen
Then  each is `409 location_in_use` whose extras name them (`routines`, `lists`, `archived_items`; photos stopped counting in spec 048) and whose detail says what to change first

### SC-040-14 A thing last seen in a place that is gone says so
Given a thing whose last place no longer exists (data from before this fix)
Then  its detail has status `place_deleted` with Elsewhere as the guess, the place view and the search still load, and a later move's commit body says "a deleted place" for where it was
And   the answer line and its earlier places say "a deleted place", never a raw id

### SC-040-15 Names in any script get their own id and are found
When  I add "ключи", "钥匙" and "चाबी"
Then  they get three different ASCII ids, searching each name finds it first, "used ключи" is understood, and "Schlüssel" still slugs to `schlussel`

### SC-040-16 The web client shows clear errors and keeps values in range (manual)
Typing 150 in "Quick look finds it (%)" saves 100, and 0 in "Stays put (h)" saves 1; both show the saved value. A non-JSON error from the server shows a toast with its text instead of a blank page. "Also save as a routine" with a long title says the routine keeps the first 60 characters. Works at 375 px and in light and dark themes.

### SC-040-17 A double tap records one way back and one undo
Given an event that moved two things, and a logged use
When  "Bring back" is sent twice at the same moment, and "Undo" on the use twice at the same moment
Then  one of each lands (one new commit each) and the second answers `409 already_returned` / `409 already_undone`

### SC-040-18 A write from another site is refused
Given lastseen running on 127.0.0.1
When  a page on evil.example sends a body-less POST to run a routine (`Origin: https://evil.example`, no `X-Lastseen` header), or uploads a photo without the header, or sends the header with that `Origin`
Then  each answers `403 forbidden_origin` ("Changes have to come from the lastseen app. If you are in it, reload the page.") and HEAD is unchanged
And   the same write with `X-Lastseen: 1` and no `Origin`, or with the app's own `Origin`, is accepted, and reads never need the header

### SC-040-19 Only this computer's own names are answered
When  a request arrives with `Host: attacker.example` (a DNS-rebinding page), or with no Host
Then  it answers `400 bad_host` naming `LASTSEEN_ALLOWED_HOSTS`, for the API and the dashboard alike
And   `127.0.0.1:8000`, `localhost:5173` and `[::1]:8000` are answered, and a name in `LASTSEEN_ALLOWED_HOSTS` (an exact name, or `*.ts.net` for any name under it) is answered too

### SC-040-20 Moving more than 200 things at once is refused
When  I move 201 things in one go, through the API or the service
Then  it answers `422 validation_error` ("Move at most 200 things at once.") and HEAD is unchanged, while 200 still works

### SC-040-21 Organise finds the same duplicates without comparing every pair in a loop
Given 2,000 synthetic names with near-duplicates among them
When  duplicates are found
Then  the pairs, their order and their similarity equal the old pair-by-pair `token_sort_ratio ≥ 90` loop
And   on the sample home, Organise's suggestions for uncategorised things equal `suggest_category` for each

### SC-040-22 The place view's "probably here" is the same, for less work
Given the sample home
When  I open the place view of every place
Then  "probably here" equals scoring every thing in the house, including for Elsewhere, where every thing has some chance

### SC-040-23 A sighting answers its blob without asking git again, and the commit count is exact
When  I log a sighting (and an older one, which doesn't rewrite the item's file)
Then  the answer's `blob` equals `git rev-parse <commit>:items/<id>.yaml`, the blob is resolved once per sighting, and the dashboard's `commits` equals `git rev-list --count HEAD`

### SC-040-24 Suggested rooms never sit on drawn rooms
Given rooms drawn over x 0–15.6 m and y 0–5.6 m
When  I add the room Utility (and then eight more)
Then  each suggested box intersects no drawn room and no other suggested box, the first one starts below the drawn rooms at their left edge, and with nothing drawn the first suggestion is at 0, 0

### SC-040-25 Overlapping rooms are saved with a warning
When  I save Utility over part of Hall
Then  the answer is 200 and `warnings` has one entry naming both rooms with the shared area in m², and the plan is saved
And   two rooms that only touch, or an overlap between two rooms I didn't send, give no warning

### SC-040-26 Furniture in a suggested room saves with its room
Given a room that is still suggested, with a zone inside it
When  I save the zone alone, and then the zone together with the room's suggested box
Then  the first is `422 parent_not_on_plan` with `place` naming the zone, and the second is 200 with both drawn in one commit

### SC-040-27 Drawing a suggested room carries its photo positions (retired by 048)
Given a photo placed at (1.5, 2) m in Study's box, and Study back to a suggested box at the same spot
When  I draw Study 12 m further right
Then  the photo's position moves by the same 12 m in the same commit (`photos_moved` is 1)
And   placing a photo in a room that isn't drawn is `409 room_not_drawn` ("Draw Study on the plan first, or press Keep suggested layout.")
And   when deleting an earlier undrawn room moves Study's suggested box, its photo positions move with it in that same commit

### SC-040-28 The plan explains suggestions, overlaps and refused saves (manual)
Moving a piece of furniture inside a dashed (suggested) room and pressing Save saves the room too. A refused save selects
the place it names and flashes its outline, besides the message. After a save that overlaps, a note under the plan names
both rooms and the area, with a Dismiss button. Suggested rooms are paler and drawn under the drawn ones. In "From photos",
an undrawn room says "Draw Study on the plan first, or press Keep suggested layout." with a button that does it, instead
of letting you place a photo that would be refused. Works at 375 px, by keyboard, and in light and dark themes.

### SC-040-29 A home whose git makes SHA-256 repositories works like any other
Given a git set up to make SHA-256 repositories, whose commit ids have 64 characters instead of 40
When  I add a thing, move it, undo the move and open its history
Then  every commit is in the index, the undo works, and `rebuild()` equals `snapshot()`
And   a home whose index missed commits because of this is rebuilt from git once, on start
