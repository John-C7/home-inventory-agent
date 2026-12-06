# 028 plan: undo and diary

| Piece | Where |
|---|---|
| `undo_commit(sha)`: checks, retractions, restored `last_seen`, one commit with `Undoes:` | `backend/lastseen/undo.py` (`UndoMixin`, mixed into `World`) |
| `Undoes:` trailer; `undo <verb>` kinds; `describe()` reads `Undoes` into the commit index | `backend/lastseen/worldrepo.py` |
| `retractions` table; `commits.undoes`; every read of sightings, checks, washes and events skips retracted ids; `undo_state()` for a page of commits; snapshot | `backend/lastseen/store.py` (`SCHEMA_VERSION` 4) |
| Rebuild routes records with `retracts` to the retractions table (uses keep their `retracted` flag too) | `store.replace_all`, `service.rebuild` |
| `describe()` sentences (pure), `field_changes`, `sentence`/`undoable`/`undone_by` on every commit row, retraction lines in the log changes, time travel without retracted sightings | `backend/lastseen/history.py` |
| `moved` / `already_there` in event responses | `backend/lastseen/events.py` |
| `recent` rows with `sha`, `sentence`, `items` | `service.summary` |
| `POST /api/commits/{sha}/undo` | `backend/lastseen/api.py` |
| `undoCommit(sha)` (an `UndoSpec` whose message comes from the response), `UndoSpec.done` as a function | `web/src/lib/undo.ts`, `app-context.tsx`, `App.tsx` |
| Undo on every everyday write; one in-flight guard per button; toast copy from the response | `AnswerCard`, `Dialogs`, `QuickLog`, `CommandPalette`, `PlaceView`, `Today`, `Events`, `Lists`, `Wardrobe`, `Organise`, `ItemPage`, `Items` |
| Diary view, pinned `?commit=` panel, field-change table, the diff behind a disclosure | `pages/History.tsx`, `components/DiffView.tsx`, `styles/pages.css` |
| The words for every everyday write (one wording per kind, mirrors the diary's place words) | `web/src/lib/copy.ts` (+ `copy.test.ts`, SC-028-16) |
| One write in flight per button (`Gate`, `useGate`) | `web/src/lib/gate.ts` (+ `gate.test.ts`, SC-028-17), `web/src/lib/undo.ts` |
| A phone-width check for the 14-day strip | `web/src/lib/media.ts` |
| Decision record | `docs/adr/0013-append-only-retraction-of-sightings-checks-events.md` |

## Decisions
- **A retraction sits next to what it retracts.** It is appended to the same day file as the original record
  (found by looking for the record's id in the commit's own files, so a time-zone change can't misplace it), and
  carries the original's `item` so the undo commit's `Items:` trailer and the History item filter find it. A use
  retracted from the Today chip keeps the iteration-2 shape (`{id, retracts, recorded_at}`).
- **Reads skip retracted ids in SQL** (`NOT EXISTS (SELECT 1 FROM retractions …)`), so the raw rows stay in the
  projection for the snapshot and for "what did this commit add". An undone event leaves the timeline and no longer
  counts as a run or as a way back, but History still shows its title.
- **`last_seen` is recomputed, not remembered.** After the retraction it is the newest sighting that is left
  (ties: the one recorded later), built exactly like `_write_sightings` builds it, so the item file is what it
  would have been without the mistake. The file is only rewritten when that changes.
- **What can be undone** is decided in one place (`_undo_problem`) for both `POST …/undo` and the `undoable` flag
  on commit rows: kinds `move`, `check`, `event`, `use`, `wear`, `laundry`; not an undo; under 24 hours old; at
  least one record not yet retracted; and for an event, no way back that still stands.
- **The undo commit has the original's kind** (`undo seen` → `move`), so the kind chips count it with what it
  undid. Verbs without a colon (`moved 3 items → Bag`) become `undo moved: 3 items → Bag`. `commit_kind` also
  maps any other `undo <verb>` to `<verb>`'s kind.
- **Time travel forgets retracted sightings.** "Where was everything then?" at a commit made before the undo
  shows the place the thing had without the mistaken sighting (the newest live sighting from a commit up to that
  one), because a retraction says the sighting never happened.
- **Toast copy comes from the response.** The undo response carries `done` ("Undone: House keys → Key bowl of the
  entry table, Hall"), and routine runs return `moved` and `already_there`.
- **Field edits are undone client-side.** An edit on the item page has Undo = PATCH the old values back (they're on
  screen already). Catalogue commits stay `not_undoable` on the server, as the table in the spec says.

## Deviations
- **ADR number.** The draft plan named ADR-0011; that number was taken (crash recovery), so the decision is ADR-0013.
- **Two web scenarios added.** The copy and the double-tap guard are pure logic, so they got automated scenarios
  (SC-028-16 `lib/copy.ts`, SC-028-17 `lib/gate.ts`) next to the manual SC-028-13.
- **Every kind label is plain words, not only `move`.** *Seen / moved*, *Outing*, *Used*, *Wore*, *Washed*, *Looked*,
  *Things*, *Plan*, *Photos*, *System*. "Outing" matches the legend "a day with an outing".
- **Extra row fields.** Commit rows also carry `undo_blocked` (why an everyday change can't be undone any more, so the
  panel can say "Undo its way back first" or "Changes can be undone for a day"), and the page carries `since` for
  "214 changes since 8 Sep". `summary().recent` rows carry `kind` too.
- **Uses are undone through the commit, everywhere.** The Undo on Today, the item page, Organise and the Wardrobe
  now calls `POST /api/commits/{sha}/undo` (so History says "You undid: used …"), and `undoUses` is gone. The × on a
  "Used today" chip still calls `DELETE /api/uses/{id}` for one use; that path now also writes the retractions table,
  so the snapshot survives a rebuild (SC-028-07 covers both).
- **An undo keeps the original's `Event:` trailer**, so filtering History by an event shows the trip and its undo.
- **An undone event is gone for good.** `GET /api/events/{id}` and **Bring back** answer 404 `undone`; History still
  shows its title, struck through. An event recorded with "Also save as a routine" keeps the routine when it is
  undone: the routine is a catalogue change.
- **A sighting that didn't set `last_seen`** (an older-dated one) is retracted without rewriting the item file; the body
  line says "a sighting taken back, still …".
- **The diary's field changes are a definition list, not a table**, so "Where: Key bowl of the entry table, Hall →
  In the car" wraps at 375 px instead of scrolling sideways.
- **Opening a change from the list closes the pinned one.** A linked change (`?commit=`) opens at the top; opening a
  row expands it in place and moves `commit=` to it. Both use `setParam` (replaceState, as in 027): a reload or a
  shared link opens the same change, and Back leaves History rather than closing the panel.
- **Activity bars on a phone are about 24 px wide, not 44.** Fourteen days at 375 px leave 24 px per bar (72 px tall),
  which meets the 24 px minimum target size. The strip is only a shortcut: the list below is grouped by day anyway.
- **Item page edits.** Every edit on the item page (category, names, tags, price, size, seasons, occasions,
  importance, "Bring it back") gets Undo by PATCHing the previous values; nothing changed means no Undo.
- **Verification fix.** The × on a "Used today" chip on Today was the one write left without an in-flight guard, so a
  double tap sent a second `DELETE /api/uses/{id}` and showed "That use was already undone." It now goes through the
  same `useGate` as the tiles and routine chips.

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- Commit detail (diary view): every object's "Where / Seen" starts in the same column (a 12rem name column) instead of right after its name, so five things in a trip read as one table.
