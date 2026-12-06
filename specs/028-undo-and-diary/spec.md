# 028: Undo every everyday write, and a History that reads like a diary

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* are checked by hand   **Date:** 2026-10-01
**Depends on:** 003 (sightings and checks), 016–018 (uses, wardrobe, lists), 020 (commit index), 021 (events), 027 (toasts with Undo), 040 (B-01/B-02 locks, B-12 schema rebuild)

## Why
lastseen keeps every change in git, so every change should be reversible. Iteration 4 only let you take
back a use:
- A mis-tap on a routine chip on Today, **Pack all**, **Seen it here**, a check, a wear or a wash was
  permanent. The wrong place stayed in "Before" and in the locator's guess for good.
- Two quick taps on **Seen it here**, a check choice or a routine chip made two commits.
- On Today a used thing jumped out of "Everything else", so the next tile slid under your finger.
- History read like git: "197 commits in your private world repo", `seen: Water bottle @ Bag` under a
  **Moved** pill, blob hashes, and a raw unified diff as the only explanation of a change.
- A link to a commit older than the first 60 rows (from Events) opened History with nothing on it.
- The same write said different things in different places ("Saved: a new version was committed",
  "Packed 1 into In your bag", "isn't at that place").

## What you get
**Undo for 24 hours.** Every everyday write shows a message with **Undo** (8 seconds; Ctrl/⌘+Z runs the newest):
**Seen it here**, **Save where it is**, a check ("not there"), **Move** on Items, a quick log, a routine chip on
Today, **Run now**, **Record event** and **Bring back** on Events, **Pack** on Lists, **Wore** and **Washed** in the
Wardrobe, and **Still there** in Organise. History has an **Undo** button on every change you can still take
back. Archiving a thing never asks first: the message says "Archived Umbrella" with Undo, and the thing comes
back. An edit on a thing's page has Undo too: it puts the old value back.

**What undo means.** Nothing is deleted from git. Undoing a change is a new commit that appends a
*retraction* (`{"id": "x_…", "retracts": "<record id>", "item": …, "recorded_at": …}`) next to each record the
change added, and puts every moved thing back where it was before. lastseen reads the world as if the
retracted records were never there: the answer card, "Before", the locator's guess, Lists, routine counts,
laundry and "Where was everything then?".

| Change | Can be undone |
|---|---|
| A sighting, a move, a pack, a photo or detector sighting (`move`) | yes, within 24 h: the things go back to their previous place |
| A check, "not there" (`check`) | yes: the guess is what it was before the check |
| An event, a routine run, a way back (`event`) | yes: the things go back, and the event leaves the timeline. Undo the way back first when there is one |
| A use, a wear (`use`, `wear`) | yes: the counts and the wardrobe go back |
| A wash (`laundry`) | yes: the garment's wears since its last wash come back |
| Adding or editing a thing, a place, a category, a list, the plan or photos | no: edit it back (the edit message has Undo) |
| An undo | no: do the change again |

The undo commit says what it did: `undo seen: House keys @ Kitchen / Counter`, a body line per object
(`- House keys: Kitchen / Counter → Hall / Entry table / Key bowl (restored)`) and the trailer `Undoes: <sha>`.

**A History you can read.** With *Show git details* off (the default):
- the header says "Your diary · 214 changes since 8 Sep";
- each row is a sentence: "You saw Water bottle in your bag", "You packed 5 things for Travel into your bag",
  "You wore Black t-shirt and Black chinos", "You looked for AirPods Pro – not in your bag",
  "You went to the gym with 3 things", "You undid: seen House keys";
- a change that was taken back is struck through with "undone";
- each kind chip has the colour dot of its bars and says what it is in plain words (*Seen / moved*, *Outing*,
  *Used*, *Wore*, *Washed*, *Looked*, *Things*, *Plan*, *Photos*), and the legend says "● a day with an outing";
- on a phone the activity strip shows the last 14 days, so the bars stay wide enough to tap;
- opening a change shows what changed in words: **Where** Key bowl of the entry table, Hall → In the car,
  **Seen** Thu 1 Oct, 07:50 → Thu 1 Oct, 18:05, **Notes** – → behind the monitor. The file diff is behind
  "File diff (for git users)".

With *Show git details* on, History looks as it did (subjects, short shas, blobs, the diff with its `@@` lines).
`#/history?commit=<sha>` always opens that change in a panel at the top, however old it is, and opening or
closing a change updates the address, so Back and a shared link work.

**Messages that say what happened.** A sighting says "House keys → Key bowl of the entry table, Hall". A check
says "AirPods Pro isn't in your bag. The guess moves elsewhere." A pack says "Packed Passport, Power bank into your
bag". A routine says "Gym: 2 moved, 1 already there". Taps that write are disabled while they save, so a double
tap makes one change; a thing you used today keeps its tile on Today, with a ✓ ×2 badge.

## API
| Call | What |
|---|---|
| `POST /api/commits/{sha}/undo` | 201 `{commit, undoes, kind, done, items: [{id, name, location_phrase}]}`. 422 `not_undoable` (kind, or an undo), 409 `too_old` (over 24 h), 409 `already_undone`, 409 `undo_return_first`, 404 for an unknown commit, 422 for a malformed id |
| `GET /api/commits`, `GET /api/commits/{sha}` | each row gains `sentence`, `undoable`, `undone_by`, `undoes` and `undo_blocked` (`too_old`, `already_undone`, `undo_return_first`, or null); an item change gains `field_changes: [{field, before, after}]`; the page gains `since` (the day of the earliest change) |
| `GET /api/summary` | `recent` rows gain `sha`, `sentence`, `kind` and `items` (030 uses them) |
| `POST /api/routines/{id}/run`, `POST /api/events` | also return `moved` and `already_there` counts |

## Scenarios

### SC-028-01 Undo a sighting restores the previous place
Given House keys seen at the Key bowl and then at the kitchen Counter in commit K
When  `POST /api/commits/K/undo`
Then  exactly one new commit `undo seen: …` of kind `move` exists, and its trailer is `Undoes: K`
And   the sightings day file gains a `{retracts: <sighting id>}` line while the original line stays byte-identical
And   `items/house-keys.yaml` names the Key bowl again, and `GET /api/items/house-keys` reports that place

### SC-028-02 Retracted sightings are invisible to reads
Given the undo from SC-028-01
When  `previous()`, `likely()` and "Where was everything then?" at K and after the undo are read
Then  none of them include the retracted Counter sighting

### SC-028-03 Undo a check
Given a `checked: Umbrella not at Coat hooks` commit C
When  C is undone
Then  `likely()` for Umbrella equals what it was before C (same order, p within 1e-9)

### SC-028-04 Undo a routine run
Given the Gym routine run in commit R, moving 3 things
When  R is undone
Then  the 3 things are back at their earlier places, `GET /api/events` leaves the event out, the routine's `runs`
      is what it was before, and `event_suggestions` doesn't count it
And   a second undo of R is 409 `already_undone`

### SC-028-05 Undo a pack and a wash
Given a pack commit P for the Travel list and a wash commit W
When  both are undone
Then  the packed rows are `at_target: false` again, and the garment's laundry state is back to its wears before the wash

### SC-028-06 Undo refusals
Given an `item: edit` commit → 422 `not_undoable`
And   a sighting commit made 25 h ago → 409 `too_old`
And   an undo commit → 422 `not_undoable`
And   an event that was brought back, undoing the trip → 409 `undo_return_first`
And   `HEAD~1;rm` → 422 `validation_error`
Then  in every case HEAD is unchanged

### SC-028-07 Rebuild equivalence with retractions
Given a world with undone sightings, a check, an event, a wear and a wash
When  `World.rebuild()` runs
Then  `Store.snapshot()` is identical to the snapshot before the rebuild, the retractions table included

### SC-028-08 Commit sentences
Given commits `seen: Water bottle @ Bag`, `checked: AirPods Pro not at Bag`, `event: Gym (3 items)` and `packed: Travel (5 items) → Bag`
When  `GET /api/commits`
Then  their sentences are "You saw Water bottle in your bag", "You looked for AirPods Pro – not in your bag",
      "You went to the gym with 3 things" and "You packed 5 things for Travel into your bag"
And   an undo reads "You undid: seen House keys", and every commit in the sample home has a sentence that isn't its subject

### SC-028-09 Field changes in commit detail
Given a sighting that moved House keys from the Key bowl to the Car
When  `GET /api/commits/{sha}`
Then  the item change has `field_changes` containing `{field: "Where", before: "Key bowl of the entry table, Hall", after: "In the car"}`
And   an edit of the notes has `{field: "Notes", before: null, after: "behind the monitor"}`

### SC-028-10 Commit rows say whether they can be undone
Given a fresh sighting, an item edit, an undone check and the undo itself
When  `GET /api/commits`
Then  only the sighting is `undoable`, the check has `undone_by` = the undo's sha, and the undo has `undoes` = the check's sha

### SC-028-11 A write's toast copy comes from the response
Given a routine run where one of three things was already there
When  `POST /api/routines/{id}/run`
Then  the response has `moved: 2` and `already_there: 1`

### SC-028-12 Undo from the toast (manual)
Given Today at 375 px
When  the Gym chip is tapped and Undo is tapped on the message within 8 s (or Cmd+Z on a computer)
Then  the things go back, and History shows "You undid: event Gym"

### SC-028-13 Double tap makes one commit (manual)
Given **Seen it here** on an answer card, a check choice or a routine chip
When  it is double-tapped quickly
Then  exactly one new change appears in History

### SC-028-14 Deep link to an old commit (manual)
Given more than 60 changes after commit X
When  `#/history?commit=X` opens
Then  a panel at the top shows X's sentence and what changed, and closing it removes `commit=` from the address

### SC-028-15 Diary and git views (manual)
Given History at 375 px in light and dark themes
When  Show git details is off
Then  rows are sentences with no hashes, an undone change is struck through, the strip shows 14 days, and nothing scrolls sideways
And   with Show git details on, rows show the subject and short sha, and the diff shows its `@@` lines

### SC-028-16 Messages for everyday writes
Given a sighting, a check, a pack, a routine run and a bulk move
When  their messages are written (`web/src/lib/copy.ts`)
Then  they read "House keys → Key bowl of the entry table, Hall", "AirPods Pro isn't in your bag. The guess moves
      elsewhere.", "Packed Passport, Power bank into your bag", "Gym: 2 moved, 1 already there" and "Moved Wallet and
      Keys → In your bag", and places are worded the way the diary words them ("into your bag", "in the kitchen")

### SC-028-17 One write per tap
Given a button whose write is still saving
When  it is pressed again (`web/src/lib/gate.ts`)
Then  the second press does nothing, other buttons still work, and the button works again once the first write
      finished or failed
