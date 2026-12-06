# 034 plan: homes and loans

| Piece | Where |
|---|---|
| `BelongingsMixin`: `set_home`, `out_of_place`, `put_back`, `lend` (out and in), `return_loan`, `loans`, `loan_views`; pure helpers `parse_due`, `person_name`, `check_person_name`, `days_between` | `backend/lastseen/belongings.py` (new) |
| `home`, `owner` in `ITEM_KEYS` and `OPTIONAL_ITEM_KEYS`; `PARENT_KIND["person"]`; `phrase()` "With Sam"; `item_view` gains `home_place`, `owner_place`, `away_from_home`, `loan`; `likely()` answers `with_person`; `_stale` skips things with a person; `location_uses` counts `loans` and `homes`; `_sighting_fields` refuses a person (`use_loans`) unless a loan writes it; `_write_sightings(…, patches=, force_body=)` | `backend/lastseen/service.py` |
| `loans` log: `LOG_DIRS`, `SAFE_PATH`, `WORLD_PATHS`; verbs `put back`, `lent`, `borrowed`, `returned`, `gave back` → move; a loan's `person` is one of the commit's places | `backend/lastseen/worldrepo.py` |
| `loans` table, `add_loans`, `loans()`, `open_loans_by_item()`, `loan()`, `LOG_TABLES`, `snapshot()`; schema 7 | `backend/lastseen/store.py` |
| Undo: refuse a loan that was returned (`undo_return_first`, in `_undo_problem`), put the owner back after an undone borrow, body lines and the message after it | `backend/lastseen/undo.py` |
| Diary: lent, got back, borrowed, gave back, put back, a home set or cleared; loan records in a commit's detail and as retractions; `home` and `owner` in field changes | `backend/lastseen/history.py` |
| Quick log: `lend`, `borrow`, `loan_return`, `home` (before the old verbs); people and places that are people never match a sighting's place | `backend/lastseen/quick.py` |
| `PATCH home/owner` (`ItemPatch`), `ItemIn.home`, `POST /api/put-back`, `POST /api/loans`, `POST /api/loans/{id}/return`, `GET /api/loans` | `backend/lastseen/api.py` |
| The leaving guard treats a person like an away place | `backend/lastseen/events.py` |
| A list can't pack into a person | `backend/lastseen/lists.py` |
| "with" for a person in the place view | `backend/lastseen/placeview.py` |
| Sample: homes for a few things (no loans, so the sample's counts stay) | `backend/lastseen/seed.py` |
| Pure web helpers with vitest: due words, loan lines, the reminder, the person options | `web/src/lib/loans.ts` |
| Lend sheet (lend or borrowed, person combobox with a new name, due date with chips) | `web/src/components/LendSheet.tsx` |
| Loan block (with whom, since when, due) with Got it back / Gave it back / Copy reminder, shared by the answer card, the thing's page and Today | `web/src/components/LoanLine.tsx` |
| Answer card: Lives at row, Put back, the loan block | `web/src/components/AnswerCard.tsx` |
| Thing's page: Lives at (place picker + Clear), Lend…, the loan block | `web/src/pages/ItemPage.tsx` |
| Organise: Out of place first, with Put back and Put everything back | `web/src/pages/Organise.tsx` |
| Today: Out on loan and Borrowed panels | `web/src/pages/Today.tsx` |
| Places: People with open-loan counts | `web/src/pages/Places.tsx`, `location_tree` gains `open_loans` |
| Pickers leave people out (`placeOptions`) | `web/src/format.ts` |
| Quick log: the new intents' chips | `web/src/components/QuickLog.tsx` |
| Types | `web/src/types.ts` |
| Styles | `web/src/styles/pages.css` (homes and loans block) |
| ADR | `docs/adr/0015-a-loan-is-a-sighting-at-a-person-plus-a-loan-record.md` |
| README note: names and homes live in the private world repo | `README.md` |

## Decisions
- **A loan is a sighting at a person plus a loan record** (ADR-0015). The sighting makes every existing reader right at once (the
  answer, Find, History, time travel), and the record keeps what a sighting can't: who, which way, the due date and where it came from.
  Getting it back is a second record that closes the first, so the log stays append-only and Undo is the ordinary retraction.
- **A closed loan is derived, not stored.** `loans.closes` names the loan a close record ends; a loan is open while no live close names
  it. Undoing a return retracts the close record, so the loan is open again with no extra code.
- **lastseen is sure while someone has it.** `service.likely()` (not `locator.py`, which is the owner's) answers `with_person` with
  p = 1.0 when the last sighting is at a person and no check came after it. A "Sam hasn't got it" check falls back to the locator.
- **People aren't places to put things.** A sighting, an event, a routine or a list at a person is refused (`use_loans`): a loan is the
  only way to say someone has a thing, so lastseen can say when and remind you. Pickers leave people out.
- **Out of place waits an hour** and ignores things on a trip that hasn't come back (the Out card already asks about those) and things
  lent out. A thing put back by id goes back whatever its age.
- **Put back of one thing** is `put back: Scissors → Kitchen / Counter / Drawer 1`; of several, `put back: 3 items` with a body line each.
- **A borrowed thing keeps its owner after you give it back.** It's still Priya's tent: it stays with Priya until you archive it.
- **No contact details.** A person is a display name you typed. A name with an email address, a phone number or a link is refused, and
  the README says names and homes are stored in the private world repo.

## Deviations
Against the iteration-5 plan (plan-draft, slice 034):
- **The quick log's "got it back" intent is `loan_return`, not `return`.** `return` is already the way back from an event
  ("back home", spec 021), and the dashboard labels it "Way back". "Gave the tent back to priya" is `loan_return` too.
- **A close record is `lc_…`, not `x_…`.** `x_…` is a retraction (ADR-0013), and `replace_all` sorts records by the
  `retracts` key; a second meaning for `x_` would make a reader guess. The close record also carries `item` and `person`,
  so the commit index lists the thing and the person for a return.
- **The `loans` table has `closes`, not `closed_at`.** A loan's `closed_at` is derived from the live close record that names
  it, so undoing a return (a retraction of the close record) reopens the loan with no extra code. Loan records also keep
  `from` (where the thing was before it was lent: Got it back's fallback) and `recorded_at`.
- **Paths in commit messages use " / "** (`item: home Scissors → Kitchen / Counter / Drawer 1`, body
  `- Scissors: Room 1 / Desk → Kitchen / Counter / Drawer 1`), like every other commit (`short_path`), not " › ".
- **One thing put back is `put back: Scissors → Kitchen / Counter / Drawer 1`**; several are `put back: N items`. Every put
  back has a body line per thing. Clearing a home is `item: no home for Scissors`.
- **An unknown home is 422 `unknown_place`** (like `unknown_category`), not 404: the item exists, the value is wrong.
- **People aren't places to put things.** The plan didn't say what a sighting, event, routine or list at a person does;
  they're refused (`use_loans`), so a loan is the only way to say someone has something. Pickers and "recent places" leave
  people out, a routine's run skips a thing that's lent out (it's listed as skipped), the leaving guard treats a person
  like an away place, and the stale queue skips things with someone.
- **`owner` can be set with `PATCH` too** ("this is Priya's" without a loan); only borrowing sets it otherwise.
- **`POST /api/loans` takes `items`** as well as `item`, so "lent the drill and the ladder to sam" is one commit, and
  `location` for a borrowed thing (where it is now, a sighting in the same commit).
- **Refusals the plan didn't list:** lending a thing that isn't yours (409 `not_yours`), lending from a time before its last
  sighting (422), a due date before the loan (422), a person that is another kind of place (422 `not_a_person`), a name with
  an email address, a phone number or a link (422), and Got it back with nowhere to go (422, asks for `to`).
- **Undo:** undoing a loan that was returned since is refused (409 `undo_return_first`, decided in `_undo_problem`), and
  undoing `borrowed:` puts the thing's `owner` back to what its file said before that commit.
- **`with_person` gives way to a check.** A "not there" at the person after the loan ("Sam hasn't got it") hands the thing
  back to the locator, as for any place.
- **`location_tree` gains `open_loans`** on people (the Places page's counts), and `location_uses` gains `homes` and
  `loans` (so a place that is a thing's home can't be deleted either: 409 with `homes`).
- **The sample gives 9 things a home and has no people or loans**, so its counts (33 things, its places) stay as tests
  and screenshots know them; the headphones and the water bottle are out of place in it.
- **A person's place page** lists what they have with **Open** instead of Still here / Not here / Move, and no Confirm all.
- **The quick log's home has Undo** in the dashboard: the preview says where each thing lived before (`was`), and Undo
  patches that back (a home is a catalogue edit, which the server doesn't undo). The command palette says the same
  words as the quick log for the new intents.
- **"next friday" is the coming Friday**, the same as "friday".
- **New scenarios** beyond the plan: SC-034-12 (undo), -13 (refusals), -14 (diary), -15 (quick returns, borrowing, homes),
  -16 (due dates in words, pytest and vitest), and two manual ones (-17 the Lend sheet, -18 Organise).

### Found in verification (fixed)
- **Borrowing a thing again broke `rebuild()`.** Borrowing Priya's tent a second time "set" an owner it already had: the file
  didn't change, so git left it out of the commit, but the projection gave the tent that commit as its version, and a rebuild
  (which takes the last commit that changed the file) disagreed. `_write_sightings` now writes a patched item only when a field
  really changes (SC-034-10 covers a second borrow).
- **The quick log took the way back from a trip for a loan.** "got back from the gym", "got back home" and "the kids returned
  from school" matched "got <thing> back" and answered "Gym bag isn't on loan". A line whose thing starts with "from" or "home"
  is left to the older verbs now, and "we go in the car" (a pronoun before "go in") is no longer a home (SC-034-15).
- **A thing archived while lent could never come back.** Got it back answered 404, so the loan stayed open on Today and the
  person couldn't be deleted. A return now reads the thing even when it's archived (SC-034-05).
- **Pack everything packed things someone else has.** It wrote a sighting in the bag for the lent drill and left the loan open.
  It now leaves them out, like a routine's run; a thing ticked by hand is still packed (SC-034-04).
- **A person could be renamed to an email address or a phone number** (`PATCH /api/locations/{id}`), and given a phrase with
  one when created. Both are checked like a new name now (SC-034-13).
- **Deleting a person a thing belongs to left `owner` pointing at nobody.** `location_uses` counts `owns`, and the delete is
  409 "Rope is Jo's" (SC-034-09).
- **People said "has 1 thing" for a thing you borrowed from them.** `open_loans` counts only your things they have; the new
  `borrowed_from` counts theirs you have, and Places shows both (SC-034-09).
- **A borrowed thing you gave back couldn't be borrowed again from its page.** Lend… was hidden for things with an owner; the
  page now has **Borrow again…**, which opens the sheet on "I borrowed it".

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- Organise › Out of place reads "lives at the top of the nightstand, Room 1" (`placeWords`, it said "lives at Top of the nightstand"), its Put back button is named "Put Wallet back into your bag", and the thing page's toast after setting a home is worded the same way.
- The Lend sheet opens on the right on wide screens like the other sheets (at 1280 px it was a bottom sheet the full width of the window).
- Today's loan rows line up with the panel's title; an overdue row's tint bleeds into the panel's padding instead of indenting every row.

## Locator proposal (T9, [HAND], not applied)
`locator.py` is the owner's. Two changes would let the locator itself use homes and loans; `service.likely()` already short-cuts the
loan case, so these are for the owner's rewrite (spec 010):

```diff
+HOME_WEIGHT = 2.0          # a home counts like two fresh sightings in the habit prior
+
 def likely(
     *,
     last: Observation | None,
     sightings: Iterable[Observation],
     checks: Iterable[Observation],
     stickiness_hours: float,
     search_recall: float,
     ancestors: Callable[[str], list[str]],
     now: datetime,
+    home: str | None = None,
+    people: frozenset[str] = frozenset(),
 ) -> dict[str, float]:
     """Return {location: probability}, summing to 1. Empty if the item was never seen."""
     if last is None:
         return {}
+    checks = list(checks)
+    # With a person, it's with them until a check says otherwise: no decay towards habits.
+    if last.location in people and not any(c.at > last.at for c in checks):
+        return {last.location: 1.0}
     sightings = list(sightings)
     places: list[str] = []
@@
     if last.location not in places:
         places.append(last.location)
+    if home and home not in places:
+        places.append(home)
@@
         weights[s.location] += w
+    # Where it belongs pulls the habit towards it, so the decay settles there rather than only on counts.
+    if home:
+        weights[home] += HOME_WEIGHT
     total = sum(weights.values())
```
The service would pass `home=doc.get("home")` and `people=frozenset(<person place ids>)`. Nothing else changes.
