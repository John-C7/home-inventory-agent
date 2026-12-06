# 034: Homes and loans: where a thing belongs, a put-back queue, lending and borrowing

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T8)   **Date:** 2026-10-03
**Depends on:** 002 (places), 003 (sightings), 005 (locator), 016 (quick log), 021 (events), 027 (components, toasts with Undo),
028 (Undo, the diary), 029 (place pickers, quick-log choices), 030 (truthful answers), 032 (Organise, the leaving guard),
040 (B-03 typed edits, B-09 places in use, B-12 schema)

## Why
lastseen knows where you last saw a thing, but not where it belongs or who has it. Two of the commonest ways things get lost:
- **After tidying, nothing is where it lives.** "The scissors belong in the kitchen drawer. Show me what's out of place, and let me
  put it all back with one tap."
- **"I lent the drill to a friend months ago."** Organise already asks "Keep, lend, sell or donate?", but nothing records a loan,
  and "gave passport to mum" in the quick log answered "No items matched".

## What you get
**A home for each thing.** On a thing's page, **Lives at** says where it belongs (a place in your home, or an away place like the
car). Setting it is one catalogue commit: `item: home Scissors → Kitchen / Drawer 1`. Clearing it is `item: no home for Scissors`.
The answer card then has a **Lives at** row, and when the thing is somewhere else, **Put back** (one sighting at its home, with Undo).

**Out of place.** Organise's first queue lists the things that have a home and were last seen somewhere else more than an hour
ago, by home and then the longest away first: "Scissors · Desk top of the desk, Room 1 · 2 d ago · lives at Drawer 1 of the
counter, Kitchen".
Each row has **Put back**; **Put everything back** puts them all back in one commit (`put back: 3 items`, a body line per thing),
with Undo. Things lent out, and things on a trip that hasn't come back yet, aren't out of place.

**Lending.** **Lend…** on a thing's page opens a sheet: who has it (one of the people you lent to before, or a new name), and an
optional date you'd like it back. Saving is one commit, `lent: Drill → Sam`, that holds the sighting "With Sam", the loan record
and, for a new name, the person. From then on:
- the answer card says **With Sam since 8 Sep (lent) · due Fri** with **Got it back**, and lastseen is sure where it is
  (no guessing between shelves while Sam has it);
- Today has an **Out on loan** panel: "Drill — with Sam for 23 days (due Fri)", tinted when it's overdue, with **Got it back** and
  **Copy reminder** ("Hi Sam, could I have the drill back?");
- it isn't "not seen for 14 days" in Organise, and the leaving guard doesn't tell you you're leaving without it.

**Got it back** closes the loan and puts the thing back at its home, or where it was before the loan (`returned: Drill ← Sam`), with
Undo. Undo of the lending itself is refused once you've got it back: undo the return first.

**Borrowing.** The same sheet has **I borrowed it**: the thing is someone else's (`owner`), and Today has a **Borrowed** panel
"Tent — Priya's, borrowed 3 Sep" with **Gave it back** (`gave back: Tent → Priya`: the tent is now with Priya and the loan closes).

**People.** A person is a place of the new kind `person` under Home, named as you typed it ("Sam", "Mum"). lastseen keeps no contact
details: a name with an email address, a phone number or a link is refused. The Places page lists them under **People**, each with
how many of your things they have. A person who has something of yours can't be deleted.

**The quick log** understands lending, in your words, with a preview first:
- "lent the drill to sam till friday", "gave passport to mum" → lend (the preview says "new person: Sam" when Sam is new, and the
  due date: the coming Friday);
- "sam gave back the drill", "got the drill back", "got the drill back from sam" → got it back;
- "borrowed priya's tent", "borrowed the tent from priya" → borrowed;
- "gave the tent back to priya" → gave it back;
- "scissors live in the kitchen drawer", "the passport belongs in the wardrobe" → its home.

## Data
- `items/<id>.yaml` gains `home` (a place id) and `owner` (a person id, or none for yours), after `category_source`. Both are left out
  of the file while empty, so files written before 034 don't change.
- `locations.yaml`: a place of kind `person` has parent `home`; its phrase reads "With Sam".
- New append-only log `loans/YYYY/MM/DD.jsonl` (by the loan's day):
  `{id: "l_…", item, person, direction: "out" | "in", at, due: "YYYY-MM-DD" | null, from, note, recorded_at}`.
  `from` is where the thing was before it was lent (null for a borrowed one). Getting it back appends
  `{id: "lc_…", closes: "<loan id>", item, at, recorded_at}`. Undo retracts either (ADR-0013), so an undone return opens the loan again.
- Projection: a `loans` table (`id`, `item`, `person`, `direction`, `at`, `due`, `closes`, `doc`, `commit_sha`); a loan is closed when
  a live close record names it. `SCHEMA_VERSION` 7. `rebuild()` reads `loans/` with the other logs and `snapshot()` includes it.
- Verbs: `put back`, `lent`, `borrowed`, `returned`, `gave back` → `move` (and their undos). A home edit is an `item:` commit (catalogue).

## API
| Call | What |
|---|---|
| `PATCH /api/items/{id}` | `{home: "<place id>" \| null}` and `{owner: "<person id>" \| null}`. A home must exist, can't be Home, Somewhere else or a person (422) |
| `GET /api/items/{id}`, search results | gain `home_place`, `owner_place` (place views or null), `away_from_home` and `loan` (the open loan: `{id, person, person_name, direction, at, due, days, overdue_days}`). `status` is `with_person` and `likely` is `[{location: <person>, p: 1.0}]` while the last sighting is at a person and no check came after it |
| `GET /api/organise` | gains `out_of_place: [item view + {home_place, since}]` |
| `POST /api/put-back` | `{items?}` → 201 `{count, commit, items: [{id, name, from, to, phrase}], skipped}`, one commit. Without `items`, every out-of-place thing. 422 `no_home`, 409 `on_loan`, 409 `nothing_to_put_back` |
| `POST /api/loans` | `{item, person, direction: "out" \| "in", due?, at?, note?, location?}` → 201 `{loan, commit, person, created_person}`. `person` is a person's id or a name (a new name creates the person in the same commit). `location` (borrowed only): where the borrowed thing is now. 409 `already_on_loan`, 409 `not_yours`, 422 for a bad name, date or place |
| `POST /api/loans/{id}/return` | `{to?, at?}` → 201 `{loan, commit, to, phrase}`. Lent: back to `to`, else its home, else where it was before. Borrowed: to the owner. 409 `already_returned`, 404 for an unknown or undone loan |
| `GET /api/loans?open=1` | `[{…loan, item, person: {id, name, phrase}, days, overdue_days, closed_at}]`, overdue first, then the longest out |
| `DELETE /api/locations/{id}` | 409 `location_in_use` also counts `loans` (open loans to the person), `homes` (things that live there) and `owns` (things that are the person's) |
| `GET /api/locations` | a person has `open_loans` (your things they have) and `borrowed_from` (their things you have) |
| `POST /api/quick` | intents `lend`, `borrow`, `loan_return`, `home`; the preview has `person: {id, name, new}`, `due` and `loan` |

## Scenarios

### SC-034-01 Setting a home is a catalogue commit
Given `PATCH /api/items/scissors {home: <Drawer 1 of the kitchen counter>}`
Then  one commit `item: home Scissors → Kitchen / Counter / Drawer 1` of kind `catalogue` exists and the item's YAML has `home`;
      `{home: "home"}` and `{home: "elsewhere"}` are 422, `{home: "nope"}` is 422 `unknown_place`, a person is 422, and none of
      them commits; `{home: null}` clears it (`item: no home for Scissors`) and the YAML has no `home` line

### SC-034-02 Out of place queue
Given Scissors (home Drawer 1) last seen on the desk 2 h ago, Tape (home the desk) on the desk, Drill (home the garage shelf) lent to
      Sam, Glue (home the drawer) put on the desk 10 minutes ago and Torch (home the drawer) taken to the office by an open event
When  `GET /api/organise`
Then  `out_of_place` is only Scissors, with its `home_place` and `since`

### SC-034-03 Put back is one commit
Given 3 out-of-place things
When  `POST /api/put-back {}`
Then  one commit `put back: 3 items` of kind `move` holds 3 sightings, one at each home, and 3 body lines
      (`- Scissors: Room 1 / Desk → Kitchen / Counter / Drawer 1`), and `out_of_place` is empty; putting one back by id writes
      `put back: Scissors → …`; a thing without a home is 422 `no_home`, and with nothing to put back it's 409

### SC-034-04 Lending to a new person
Given no person "Sam"
When  `POST /api/loans {item: "drill", person: "Sam", direction: "out", due: "2026-10-09"}`
Then  one commit `lent: Drill → Sam` holds the new person place, a sighting at it and the loan record (with `from`);
      `GET /api/items/drill` has status `with_person`, likely `[{location: "sam", p: 1.0}]` and the open `loan`; the drill isn't
      stale in Organise, the leaving guard leaves it out, a routine's run and a list's Pack everything skip it, and a
      "not there" check at Sam hands it back to the locator

### SC-034-05 Getting it back
Given the loan from SC-034-04 and Drill's home the garage shelf
When  `POST /api/loans/{id}/return {}`
Then  one commit `returned: Drill ← Sam` closes the loan and Drill is on the garage shelf; without a home it goes back to where it was
      before the loan, and `{to}` sends it anywhere else; a second return is 409 `already_returned`; a thing archived while
      it was lent can still come back, so its loan doesn't stay open for good

### SC-034-06 Open and overdue loans
Given a loan due 3 days ago and one with no due date
When  `GET /api/loans?open=1`
Then  both are listed, the overdue one first with `overdue_days == 3`, the other with `overdue_days` null; a returned loan isn't listed

### SC-034-07 Borrowed things
Given `POST /api/loans {item: "tent", person: "Priya", direction: "in"}`
Then  one `borrowed: Tent ← Priya` commit sets the Tent's `owner` to `priya`; after its return, a `gave back: Tent → Priya` commit puts
      the Tent at the Priya place and the loan closes; lending a thing that isn't yours is 409 `not_yours`

### SC-034-08 Quick-log lending
Given `POST /api/quick {text: "lent the drill to sam till friday"}`
Then  the preview has intent `lend`, item drill, person `{name: "Sam", new: true}`, `due` the coming Friday, and HEAD is unchanged;
      with `apply: true` one `lent:` commit is written; "gave passport to mum" lends the passport to a new person Mum

### SC-034-09 Person places with open loans can't be deleted
Given an open loan to Sam
When  `DELETE /api/locations/sam`
Then  409 `location_in_use` with `loans == 1`; a place that is a thing's home is 409 with `homes == 1`, and a person a thing
      belongs to (`owner`) is 409 with `owns == 1`; in `GET /api/locations` each person has `open_loans` (how many of your
      things they have) and `borrowed_from` (how many of theirs you have)

### SC-034-10 Rebuild keeps homes and loans
Given homes, an open and a closed loan, an undone loan, a borrowed thing and one borrowed again after it was given back
When  `World.rebuild()`
Then  `Store.snapshot()`, loans included, is identical

### SC-034-11 Loans on Today (manual)
Given an overdue loan, then Today shows "Drill — with Sam for 23 days (3 days overdue)" tinted. **Got it back** puts it home and shows
an Undo toast; **Copy reminder** copies "Hi Sam, could I have the drill back?". At 375 px the rows wrap without sideways scrolling,
in light and dark.

### SC-034-12 Undo for loans
Then  undoing `lent:` retracts the loan and the sighting (the drill is back where it was, the loan is gone); undoing `returned:` opens the
      loan again and the drill is with Sam; undoing `borrowed:` clears the owner; undoing `lent:` after the return is 409
      `undo_return_first`; undoing `put back:` puts the things back where they were

### SC-034-13 Loans refuse what makes no sense
Then  lending a thing already on loan is 409 `already_on_loan`; a name with an email address, a phone number or a link is 422; a due
      date before the loan is 422; a sighting, an event or a list at a person is 422 `use_loans`; a person that is another kind of
      place is 422; an archived thing is 404; renaming a person (or giving them a phrase) with contact details is 422; and none of
      them commits

### SC-034-14 The diary says what happened
Then  History says "You lent Drill to Sam", "You got Drill back from Sam", "You borrowed Tent from Priya", "You gave Tent back to
      Priya", "You put Glue, Scissors and Tape back where they live", "You said Scissors lives at Drawer 1 of the counter, Kitchen" and
      "You undid: lent Drill"; a commit's detail lists the loan records ("Drill: lent to Sam, due Fri 9 Oct")

### SC-034-15 Quick-log returns, borrowing and homes
Then  "sam gave back the drill", "got the drill back" and "got the drill back from sam" are `loan_return` for the open loan (a name that
      isn't the borrower is a problem); "borrowed priya's tent" and "borrowed the tent from priya" are `borrow`; "gave the tent back to
      priya" is `loan_return`; "scissors live in the kitchen drawer" is `home` and applying it is one `item: home` commit; "got back
      from the gym" and "got back home" are the way back from a trip, not a loan, and "we go in the car" isn't a home; nothing
      writes before `apply`

### SC-034-16 Due dates in words
Then  `parse_due` reads "friday" as the coming Friday (next week's on a Friday), "tomorrow", "next week", "2026-10-09", "9 oct" and
      "oct 9", and nothing else; the web's words read "due today", "due tomorrow", "due Fri", "due 9 Oct", "3 days overdue", "with Sam
      for 23 days" and the reminder "Hi Sam, could I have the drill back?"

### SC-034-17 Lend from a thing's page (manual)
At 375 px on the Drill's page: **Lend…** opens a sheet; typing "Sa" offers Sam, typing a new name offers "New person: …"; "In a week"
fills the date; **Lend** closes the sheet, the page says "With Sam since today (lent) · due …" and the toast has Undo. Keyboard only:
Tab reaches every control, Esc closes the sheet and the focus goes back to **Lend…**.

### SC-034-18 Out of place in Organise (manual)
Organise opens with **Out of place (N)**; **Put back** on a row and **Put everything back** each show an Undo toast, and the queue
empties; the answer card of a thing away from home has a **Lives at** row and **Put back**.
