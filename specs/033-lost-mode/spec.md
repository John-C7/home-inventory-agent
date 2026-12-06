# 033: Lost mode, a guided search that learns what each place costs to search

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T9)   **Date:** 2026-10-02
**Depends on:** 003 (checks), 005 (locator: `likely`, `search_order`), 021 (events), 027 (components, toasts with Undo),
028 (Undo, the diary), 030 (truthful answers, `checked_not_at`), 031 (the plan on a phone), 040 (B-05 future checks, B-12 schema)

## Why
"I can't find my passport and I'm leaving in 20 minutes. Tell me where to look first, then next, and stop me
looking in the same place twice." That is the moment lastseen exists for, and in iteration 4 it didn't help:
- **Checked — not there** was a dialog that closed after one place. You reopened it from the card for every
  place you ruled out, and never saw the new order inside it.
- Only the first place got **check first**. The rest of the order was a line of small text.
- The order divides chance by how long a place takes to search (`search_cost_s`), but you typed that number by hand
  and lastseen never learnt it.
- When every place was ruled out, the card's **Help me find it** opened the same one-shot dialog.
- On the map, **Where's…** was a select of every thing with no typing, and it showed only the top guess.

## What you get
**Lost mode** (`#/lost/<thing>`): one screen that walks you through the search.
- A big card says where to look: "Look here first · Top shelf of the desk, Room 1 · 41% likely · about 20 s to look". Under it,
  **Found it here** and **Not here**, big enough to hit with a thumb.
- **Not here** is the ordinary "not there" check (one commit, with Undo). The order is worked out again at once,
  and the card moves to the next place. A place you ruled out in this search, or in the last day, goes to the
  end of the list and is never offered first again.
- **Found it here** logs a sighting there and closes the search in one commit, with Undo: "Found Passport after
  3 stops". The screen says "Found Passport in your bag · 3 stops · 6 min".
- A strip shows the search so far: the places you ruled out (struck through, with when), then the places still
  to try, numbered. Tap one to look there next.
- A timer says how long you've been looking.
- The room of the current place is drawn below the card, with the places to try as numbered pins and the current
  one outlined.
- After the places lastseen thinks likely come the other places it has been ("it was here 3 d ago"), though the
  locator gives them under 1%.
- **Places like it**: when the list runs out, lastseen offers places where your other things of the same kind
  are ("MacBook charger is here"), then the other places in the room where it was last seen ("near Coat hooks,
  where it was last seen"). Any other place can be picked too.
- **Somewhere else?** When lastseen thinks there's at least a 30% chance it's somewhere it doesn't track, or
  you've ruled out every place it knows, it lists where the thing went lately: "At the office · taken there with
  “Office by car” on Wed", "In the car · you had it there on Mon". Tapping one makes it the place to look.
- **Give up for now** ends the search in one commit ("searched: Passport (gave up after 4 stops)"), with Undo.
  The places you ruled out stay ruled out for a day, so the answer card still says "Not at …".
- Reloading the page continues the same search (its id is in the address).

**Ways in.**
- The answer card's **Help me find it**: the main button once you've ruled a place out, a quiet one before.
  It replaces **Checked — not there** on the card; the thing's own page keeps both.
- The command palette: "Help me find Passport" under the things that match, and typing "lost my passport" makes
  it the first row.
- The quick log: "can't find my passport", "lost my keys", "where did I put the charger", "looking for the
  umbrella" open lost mode for that thing. Nothing is written.
- The map's **Where's…** is a search box now (it finds things by any name, like Find), with the order as numbered
  chips under it: "Check: 1 Drawer 1 of the desk 62% → 2 Side table of the sofa 18% → 3 In your bag 9%". A chip
  opens that place's sheet; **Help me find it** opens lost mode. The plan draws the same numbered pins.

**lastseen learns how long places take to search.** Each finished search stores when each stop was made. The
time from one stop (or the start) to the next "not here" is what that place took to search. After 3 such
searches of a place, if they took more than 50% longer or shorter than its search time, Organise shows it
under **Search times**: "Drawer 1 of the desk, Room 1 takes about 90 s to search, not the 20 s set (3 searches)"
with **Update to 90 s** (with Undo) and **Keep 20 s** (hides it on this device). Nothing changes by itself.

## Data
- A search in progress isn't stored anywhere but the address bar. Each **Not here** is the existing check record
  (`checks/YYYY/MM/DD.jsonl`) with one more key, `session`.
- A finished search is one record in the new append-only log `searches/YYYY/MM/DD.jsonl`:
  `{id: "q_…", item, session: "qs_…", started_at, ended_at, result: "found" | "gave_up", found_at, stops: [{location, at, result}]}`.
  The stops are the session's live checks in order, then the find. `started_at` is the session id's own time.
- **Found** is one commit: `found: Passport @ Bag` (kind `move`), body `- after 3 stops, 6 min`, with the sighting
  (source `manual`, note `found after 3 stops`), the item file and the search record. **Give up** is one commit:
  `searched: Passport (gave up after 4 stops)` (kind `check`), body `- looked in …, 6 min`, with the search record.
  Both are undoable (028): the undo retracts the record (and the sighting), and the search is open again.
- Projection: a `searches` table (`id`, `item`, `session`, `started_at`, `ended_at`, `result`, `doc`, `commit_sha`);
  schema 6. `rebuild()` reads `searches/` with the other logs and `snapshot()` includes it.

## API
| Call | What |
|---|---|
| `GET /api/lost/{item}?session=` | Writes nothing. `{item, session, started_at, status, order, stops, elsewhere_p, elsewhere_hints, similar, ended}`. Without `session` a new id is made. `order`: `[{location, phrase, kind, p, cost_s, why, seen_at, checked_at}]`: the locator's search order (p ÷ seconds, `why: "likely"`) without Somewhere else, then the other places it was seen at, newest first (`why: "before"`, `seen_at`), with places checked in this session or in the last 24 h (since it was last seen) at the end. `stops`: this session's checks, oldest first. `elsewhere_hints` (when p(Somewhere else) ≥ 0.3 or nothing is left to try): `[{location, phrase, reason, event, at, checked_at}]`, from events that moved it in the last 30 days and away places it was seen at. `similar`: up to 4 places where other things of its category are now (not for "Other"), then the other places in the room where it was last seen, each with a `reason`. `ended`: the session's search record, once it's finished |
| `POST /api/lost/{item}/stop` | `{session, location, result: "not_here" \| "found"}` → 201 with the new view and `commit`. `not_here` is `record_check` with the session (same validation: no future, not Home); `found` is one commit (above). 409 `already_checked` for a place this search already ruled out, 409 `search_ended` after the search was finished, 422 for a bad session id, Home or Somewhere else |
| `POST /api/lost/{item}/end` | `{session}` → 201 with one `searched:` commit; 200 with `commit: null` when the search has no stops (nothing to keep) |
| `GET /api/organise` | gains `search_cost_suggestions: [{location, phrase, current_s, own_s, observed_s, samples}]` |
| `POST /api/quick` | "lost …", "can't find …", "cannot find …", "where did I put/leave …", "looking for …", "help me find …" → `intent: "search"`, `navigate: "#/lost/<id>"`. Applying writes nothing |

## Scenarios

### SC-033-01 Starting lost mode writes nothing
Given Passport last seen at Drawer 1 of the desk, and seen in the bag and on the wardrobe's top shelf before
When  `GET /api/lost/passport`
Then  HEAD is unchanged, `session` is a new `qs_…` id, and `order` has no Somewhere else, is sorted by p ÷ cost,
      and each entry has `phrase`, `p` and `cost_s`

### SC-033-02 Not here re-ranks via a check commit
Given a session S
When  `POST /api/lost/passport/stop {session: S, location: <the first place>, result: "not_here"}`
Then  exactly one `checked:` commit is added, its check record has `session: S`, the returned order no longer has that
      place first (it's last, with `checked_at`), and `stops` lists it

### SC-033-03 Found writes the sighting and the session in one commit
Given two "not here" stops in S
When  `stop {location: "bag", result: "found"}`
Then  exactly one commit `found: Passport @ Bag` of kind `move` contains the sighting line and a search record with
      3 stops and result `found`; `GET /api/items/passport` is in the bag; the view's `ended` says found

### SC-033-04 Giving up
Given session S with 4 stops
When  `POST /api/lost/passport/end {session: S}`
Then  one `searched:` commit of kind `check` contains a search record with result `gave_up` and 4 stops, and the
      item's `last_seen` is unchanged; with no stops, nothing is written

### SC-033-05 Learnt search cost suggestions
Given 3 finished searches where "not here" at Drawer 1 of the desk (search cost 20 s) came about 90 s after the
      previous stop
When  `GET /api/organise`
Then  `search_cost_suggestions` has `{location: "room-1-desk-drawer-1", current_s: 20, observed_s ≈ 90, samples: 3}`;
      with 2 searches it is absent, and after `PATCH search_cost_s: 90` it's gone

### SC-033-06 Elsewhere hints from trips
Given MacBook charger taken to the office by the "Office by car" event this week, and every place in its order (the bag,
      the desk top, the office) ruled out in this search, so nothing is left to try
When  `GET /api/lost/macbook-charger?session=S`
Then  `elsewhere_hints` has the office with a reason naming “Office by car” and its `checked_at`; at the start, with places
      left to try and p(Somewhere else) under 0.3, there are none

### SC-033-07 Quick "lost my passport" navigates
Given `POST /api/quick {text: "can't find my passport", apply: true}`
Then  `intent == "search"`, `navigate == "#/lost/passport"` and HEAD is unchanged; "lost my keys" offers the car key
      fob as an alternative, and "can't find" alone isn't ready (applying it is 422)

### SC-033-08 Rebuild keeps sessions
Given a found search, a search you gave up and an undone one
When  `World.rebuild()`
Then  `Store.snapshot()`, searches included, is identical

### SC-033-09 Lost mode on a phone (manual)
Given 375 px, when **Help me find it** is tapped on the umbrella's card, then the big card names the top place.
**Not here** twice re-ranks (the second card is a place like it), and **Found it here** shows the toast
"Found Umbrella after 3 stops · Undo". Undo puts the search back. Works one-handed, in light and dark.

### SC-033-10 Undo a find
Given a found search
When  its commit is undone
Then  the sighting and the search record are retracted, the thing is back where it was, the session is open again
      (`ended` is null), and History says "You undid: found Passport". Undoing a search you gave up opens it again too
      ("Undone: the search for Passport. It's open again."), with its stops kept

### SC-033-11 Lost mode refuses what makes no sense
Then  a place already ruled out in this search is 409 `already_checked`; a stop or an end after the search finished is
      409 `search_ended`; Home is 422 `too_vague`, Somewhere else is 422; a session id that isn't `qs_…`, or is in the
      future, is 422; an archived thing is 404; and none of them commits

### SC-033-12 The diary says what happened
Then  History says "You found Passport in your bag after 3 stops" and "You looked for Passport in 4 places and stopped
      for now"; the commit's detail lists the search record

### SC-033-13 Places like it when the list runs out
Given every place in the order ruled out in this search
Then  `similar` lists first places where other things of the same category are now, then places near where it was last
      seen, never one already in the order; the umbrella (the only thing in "Other") gets the other places in the Hall,
      a spot rather than the furniture it's on

### SC-033-14 Lost mode's words
Then  the next place is the first one not ruled out (or the one you picked), the timer reads "0:42" and "1:02:05", the
      toast reads "Found Umbrella after 3 stops" ("in the first place you looked" for one), a search time reads
      "90 s", "4 min" or "1 h", the map's chips skip places ruled out in the last day, and in the command palette
      "lost my snorkel" is the first row and the best match offers "Help me find …"

### SC-033-15 Where's… on the map (manual)
On the map, type "char" in **Where's…** and pick MacBook charger: the chips read "Check: 1 In your bag … → 2 …", the plan
shows numbered pins, a chip opens its place sheet, and **Help me find it** opens lost mode. At 375 px it wraps.

### SC-033-16 Search times in Organise (manual)
After 3 timed searches, Organise shows **Search times** with **Update to 90 s** (a message with Undo) and **Keep 20 s**.
