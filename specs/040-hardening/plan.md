# 040 plan: hardening

| Fix | Where |
|---|---|
| B-12 schema rebuild | `store.py` `Store.__init__`: read `meta.schema` first; if missing or old, `DROP TABLE` every projection table, then run `SCHEMA`. `World.__init__` already rebuilds when `schema` differs. CLAUDE.md rule now says "a table or a column". |
| B-01 lost updates | `service.py` `update_item` reads and writes under `self._lock`; `archive_item` too. `_write_sightings` re-reads each item inside the lock (`self._item(id, allow_archived=True)`), so the `>=` comparison and the rewrite use fresh state. The RLock makes the nested acquire safe. |
| B-02 lost creates | `World._mutate_list(table, fn, message, when)`: under the lock, read the current docs, `fn(docs) → (docs, result)`, commit `<table>.yaml`, `put_list`, `_reload`. Categories, places, outfits, lists and routines go through it; `save_plan` takes the lock around its read too. Ids are chosen inside `fn`. |
| B-03 typed edits | `api.py`: `CategoryPatch`, `LocationPatch`, `ItemPatch`, `ListPatch`, `OutfitPatch` (all fields optional; unknown fields are ignored so an older web build keeps working), dumped with `exclude_unset=True` so `null` still clears a value. Service: `_category_behaviour` checks all four behaviour keys; `update_location`/`create_location` check `search_cost_s`; notes are cleaned and capped. `Categories.tsx` clamps before saving. |
| B-04 clear errors | `util.parse_when(value, field)`; used for `seen_at`, `checked_at`, `used_at`, `washed_at`, an event's `at`, the way back's `at`, and `event_suggestions(at)`. `create_app` handles `StarletteHTTPException` (404/405 → `not_found`/`method_not_allowed`) and `Exception` (500 `internal`, logged). `api.ts` survives a non-JSON body. |
| B-05 future logs | `record_check` and `record_washes`: the same 5-minute rule as sightings; `record_check` refuses `home` as `too_vague`. |
| B-06 crash recovery | `WorldRepo.recover_dirty(dest)`: `git status --porcelain=v1 -z --untracked-files=all`; copy each dirty path to `data/recovered/<stamp>/`, then reset only those paths (`git reset -- <paths>`, `git checkout HEAD -- <paths>`) and `git clean -fd` on the world's data dirs. Called from `World.__init__` before the head check, with a warning logged. |
| B-07 event + routine | `EventsMixin.create_event(..., save_routine=True)`: builds and validates the routine doc first (name = title[:60]), then `extra(tx)` appends the event and writes `routines.yaml`; after the commit the projection gets the routine list too. `api.py` passes the flag through. |
| B-08 bring back | `return_event`/`event_view`: skip moves whose item is archived; refuse a way back dated before the event. `_quick_event` previews only the moves `return_event` would make. |
| B-09 deleting places | `delete_location` counts photos, routines, lists and archived items and returns them as 409 extras. `likely()` answers `place_deleted` with Elsewhere when the last place is gone; `_write_sightings` says "a deleted place". |
| B-10 any script | `util.fold` drops only the combining accents (U+0300–U+036F) and keeps every letter; `util.slugify(text, prefix)` falls back to `<prefix>-<sha1[:6]>` when the ASCII slug is empty. Callers pass a prefix (`item`, `place`, `cat`, `list`, `outfit`, `routine`). |
| B-11 local only | New `guard.py`: a pure ASGI middleware `LocalOnly(app, allowed_hosts)`, added in `create_app`. Host: loopback names (`127.0.0.1`, `localhost`, `[::1]`, any port) plus `LASTSEEN_ALLOWED_HOSTS` (comma-separated; `*.ts.net` matches any name under it) → else `400 bad_host`. Writes (not GET/HEAD/OPTIONS): need `X-Lastseen: 1`; an `Origin` must be the request's own host (or both loopback, for the Vite proxy); `Sec-Fetch-Site: cross-site` is refused → else `403 forbidden_origin`. `api.ts` sends the header; the test clients send it and allow `testserver` through the env var. |
| B-13 bulk limit | `BulkIn.items: Field(min_length=1, max_length=200)`; `record_bulk` repeats it (`MAX_BULK = 200`). |
| B-14 organise | `search.near_duplicates(names, cutoff=90)`: one `process.cdist(..., scorer=fuzz.token_sort_ratio, score_cutoff=90, dtype=float64, workers=-1)`, upper triangle read row by row (the old loop's order). `taxonomy.prepare(categories, paths)` tokenises keywords and names once; `suggest(..., prepared=)` uses it; `organise()` prepares once per call. |
| B-15 place view | `Store.items_ever_seen_in(ids)`: `SELECT DISTINCT item FROM sightings WHERE location IN (…)`. `place_view` scores those (all items when Elsewhere is inside the place: the locator always gives Elsewhere a share). |
| B-16 git work | `_write_sightings(..., blobs=dict)` fills `{item: blob}` from the one `rev_parse_many` it already runs; `record_sighting` uses it, or the item's stored version blob when the sighting was older and the file wasn't rewritten. `summary()` uses `git rev-list --count HEAD`. |
| B-17 proposals | `plan.room_layout(locs)` (pure): proposals start at `x = min x of drawn rooms` (0 if none), `y = max(y + d of drawn) + ROOM_GAP_M` (0 if none), and wrap at `ROW_WIDTH_M` back to that x. `plan()` uses it. `PlanSvg` draws proposed rooms first, at `fill-opacity: .4`. |
| B-18 overlaps | `plan.room_overlaps(locs, sent)`: pairwise intersection of drawn rooms where at least one was sent, counted when it is thicker than `TOLERANCE_M` both ways (see Deviations). `save_plan` returns `warnings: [{place, overlaps, area_m2, detail}]` (also on a no-op save). `Map.tsx` shows them under the plan. |
| B-19 furniture | `Map.tsx save()`: a zone draft whose room is proposed and not drafted sends the room's suggested box too. A `DomainError` with `place` selects and flashes it (`PlanSvg flash=`). Backend unchanged. |
| B-20 photo poses | `_save_plan_locked`: old/new room boxes come from `room_layout` before and after (stored or suggested), so drawing a suggested room shifts its poses. `_set_pose` raises `409 room_not_drawn` when the room has no stored geometry. The photos tab says so and offers "Keep suggested layout". |

## Decisions
- **Recovery copies, then resets.** Nothing is ever deleted from disk: the stray files go to
  `data/recovered/<time>/` (outside the world repo, so they never get committed). Making `rebuild()`
  read from HEAD instead of the working tree is left for later; after recovery the tree *is* HEAD.
- **PATCH models allow `null`.** `null` means "inherit" for category behaviour and place search cost,
  so the models use `exclude_unset=True`, not `exclude_none`.
- **The routine name is cut, not refused.** The event title allows 80 characters and a routine 60; the
  event form can't know the routine rule, so the routine keeps the first 60 characters.

## Deviations
- **B-12: `SCHEMA_VERSION` stays "3".** 040 adds no table or column, so bumping it would only force a
  needless rebuild. The fix is in `Store.__init__` (drop every projection table when `meta.schema` is
  missing or different); SC-040-01 simulates an older database by setting its `schema` to "2". The
  first slice that adds a column (028/033/034) bumps it and gets a clean rebuild.
- **B-10: `fold()` drops only U+0300–U+036F, not every `Mn` mark.** The plan said "drop combining marks
  (category Mn)". In Devanagari and other Indic scripts the virama and anusvara are `Mn` and change the
  word, so dropping them would merge different names. The generic accents block covers Latin,
  Greek and Cyrillic accents ("Schlüssel" → "schlussel"); the slug stays ASCII as planned.
- **B-10: the hash fallback hashes the trimmed, lower-cased name**, so "Ключи" and "ключи " get the
  same base id (then `_unique` adds `-2`), and callers pass a prefix per kind (`item`, `place`, `cat`,
  `list`, `outfit`, `routine`).
- **B-07: the event that saves a routine counts as its first run** (`event.routine` is set to the new
  routine), so the routine card says "1 run" instead of "never run" right after you made it.
- **B-08: event moves now carry `archived` and `returnable`.** `returnable` is the one rule shared by
  `return_event`, `event_view.can_return`, the typed "back home" preview and the "Bring back N" count in
  Events.tsx, so the four can't disagree again.
- **B-09: the 409 detail is one sentence listing every reason** ("Gym is still in use: the routine Gym
  moves things here. Move or change those first."), and the extras keep `items` and `children` next to
  the new `photos`, `routines`, `lists` and `archived_items`. `location_view()` of a missing place says
  "a deleted place" with `deleted: true`; the answer card and item page then hide "Seen it here" and
  say to log where it is now.
- **B-06: recovery only looks at the world's own paths** (the data directories, the five list files and
  README.md), so a file the owner keeps in the repo by hand isn't swept up. A README.txt in each
  recovered folder lists what was set aside. See ADR-0011.
- **B-03: the PATCH models ignore unknown fields** (pydantic's default) instead of forbidding them, so an
  older web build that sends an extra key keeps working. `LocationPatch` has no `parent`: the service
  can't move a place to another parent, and silently ignoring it was already the behaviour. Notes are
  capped (a place's at 200 characters, its phrase at 80).
- **B-04: a request-validation 422 names the field in `detail`** ("Check search_cost_s: …") instead of
  "Some fields are invalid.", so a toast is specific. `fields[]` is unchanged.
- **B-02: `save_plan` holds the lock for its whole read-check-write** (via `_save_plan_locked`) rather than
  going through `_mutate_list`, because it writes `scans/*.yaml` in the same commit.

- **B-11: the Host list is loopback + `LASTSEEN_ALLOWED_HOSTS`, not `*.local`/`*.ts.net` built in.** The plan
  listed `'127.0.0.1','localhost','*.local','*.ts.net'` for Starlette's `TrustedHostMiddleware`. Two problems:
  `TrustedHostMiddleware` splits the port off at the first `:`, so `[::1]:8000` becomes `[` and is refused; and
  a built-in `*.local` would let any mDNS name on the LAN (which an attacker can announce) through. So
  `guard.LocalOnly` is a small ASGI middleware of our own: loopback names on any port (IPv6 brackets handled),
  plus exact or `*.`-suffix names from `LASTSEEN_ALLOWED_HOSTS`, which is where 026 puts the tailnet name.
  Tests allow `testserver` through that same variable (set in `conftest.py`), not by a code path.
- **B-11: an `Origin` on another loopback port is accepted**, and `Sec-Fetch-Site: cross-site` is refused. The
  plan said "an Origin must match Host". With `make web`, the page is on `:5173` and Vite forwards to `:8000`;
  if the proxy ever rewrites `Host`, the two differ while both are this computer. A page on another local port
  still can't send the header without a preflight, so nothing is opened up. Behind a TLS proxy the `Host` often
  has no port while `Origin` is `https://…`, so a missing port on either side matches the same name.
- **B-11: the 403 detail adds "If you are in it, reload the page."** A dashboard tab opened before the upgrade
  runs a bundle that doesn't send the header yet; reloading fixes it.
- **B-13: the service counts distinct ids** (it already de-duplicates), so 201 copies of one id move one thing;
  the API model caps the raw list at 200.
- **B-14: `taxonomy.suggest()` takes `prepared=`** (from `taxonomy.prepare()`, which also pre-stems the
  keywords) instead of only `paths`, and duplicates come from `search.near_duplicates()` so the pure helper can
  be checked against the old loop on 2,000 names (SC-040-21). `cdist` runs with `dtype=float64`, so the
  similarity values are the ones the loop gave, not float32-rounded.
- **B-15: the candidate filter is "ever seen in the place", or every thing when Elsewhere is inside it.** The
  locator gives every item a share for Elsewhere, so the view of Elsewhere (or a place containing it) can't be
  filtered. This relies on the current locator only giving a share to sighted places and Elsewhere; SC-040-22
  compares with scoring every thing on the sample home, so a locator rewrite that changes that will fail it.
- **B-16: `_write_sightings(..., blobs=)` fills a dict** instead of returning a tuple, so the event, list and
  bulk callers keep their signature. An older sighting doesn't rewrite the item file, so its blob is the
  projection's stored one. The count uses `git rev-list --count HEAD` rather than `store.count('commits')`:
  the index write never fails a save (`_index_commit` swallows errors), so it could undercount.
- **B-17/B-20: one pure `plan.room_layout(locs)`** decides every room's box (drawn or suggested). `save_plan`
  runs it before and after the change and shifts the poses of *every* room whose box moved, not only rooms in
  the request: drawing a room lower down moves the suggestions under it, and their photos go with them.
  Clearing a room's geometry moves its poses to its new suggested box the same way.
- **B-18: an overlap counts when it is thicker than 5 cm both ways**, not "area > `TOLERANCE_M`²" (0.0025 m²):
  two rooms drawn one 5 cm snap step into each other along a 4 m wall share 0.2 m², and that is a shared
  wall, not an overlap. The warning's `place` is the room that was sent (when both were, the first one), and a
  no-op save still reports warnings.
- **B-20: `set_pose` refuses an undrawn room with 409 even though the map builder can use a suggested box.** A
  suggested box moves when other rooms are drawn, so a pose placed in it would quietly drift. The photos tab
  explains this and offers "Keep suggested layout" for that room (and its suggested furniture) or the floor plan.

## Fixes from independent verification
An independent check of the step found five defects; each now has a regression test.
- **B-06 discarded a hand edit without copying it.** `recover_dirty` copied only the world's own paths
  but then ran `git checkout HEAD -- .`, which reset *every* tracked file. A tracked file of the
  owner's outside `WORLD_PATHS` lost its uncommitted change and was never copied. Now only the copied
  paths are unstaged and checked out (`git reset -- <paths>`, then `checkout HEAD -- <those in HEAD>`).
  Test: `test_recovery_leaves_the_owners_own_files_alone` (SC-040-09).
- **B-02 missed the room photo lists.** `add_shots`, `set_pose` and `delete_shot` read `scans/<room>.yaml`
  outside the lock: 6 photos added to one room at once kept 1. The slow part (re-encoding, storing the
  blob) still runs outside the lock; the read-add-write of the shot list now runs under it.
  Test: `test_photos_added_to_one_room_at_the_same_moment_all_land` (SC-040-03).
- **Double taps (B-01's class).** `return_event` and `retract_use` checked "already returned / undone"
  outside the lock, so two taps at once recorded two ways back. Both now check and write under the
  lock. Tests: SC-040-17 (a new scenario).
- **B-09 showed raw ids.** `phrase()` of a deleted place returned its id, so the answer line
  ("Location: room-1-desk-top-shelf") and the earlier places showed it. It now says "a deleted place".
  Test: `test_the_answer_and_earlier_places_say_a_deleted_place` (SC-040-14).
- **B-03: `{"archived": null}` un-archived a thing** (`bool(None)` is false). A `null` there is now
  ignored. Test: `test_archived_null_doesnt_bring_an_archived_thing_back` (SC-040-05).
- The way-back's malformed `at` was only tested on an event that was already returned (so a 409 came
  first); `test_a_malformed_way_back_time_is_a_clear_422` now checks the 422 on a fresh event.

## Fixes from the second independent verification (B-11 to B-20)
- **Suggested boxes also move when a place is added or deleted.** `save_plan` carried the photo positions of
  every room whose box moved, but adding or deleting a place goes through `_mutate_list`, and deleting an
  undrawn room (or giving one a fourth zone, which widens it) moves the suggested boxes after it. A photo in
  one of those (placed before B-20, or in a room whose box was cleared) was left behind. The pose shift is now
  one helper, `PlanMixin._carried_poses(before, after)`, used by `save_plan` and by `_mutate_list("locations")`,
  which writes the moved `scans/*.yaml` in the same commit and then re-lifts those maps.
  Test: `test_deleting_a_room_before_it_carries_the_photos_of_the_suggestion_that_moves_up` (SC-040-27).
- **`near_duplicates` held an n × n float64 matrix** (800 MB for 10,000 things). It now runs `cdist` on blocks
  of 500 rows against all names, so memory is about 500 × n scores; the order and values are unchanged
  (SC-040-21 runs 2,000 names, so it crosses block edges).

