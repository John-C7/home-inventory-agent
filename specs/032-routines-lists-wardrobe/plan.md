# 032 plan: routines, lists and the wardrobe

| Piece | Where |
|---|---|
| `usual_companions(past_runs, taken_ids, n=5, share=0.6, min_runs=2)` (pure) and `routine_rhythm(run_times, today)` (pure: `per_week`, `streak_weeks`, `last_8_weeks`, `usual_days`) | `backend/lastseen/events.py` |
| `leaving_check(moves, place, routine)`: critical-and-travels, usual companions, lists that pack into where the moves go; skips what's under a destination or away | `backend/lastseen/events.py` (`EventsMixin`) |
| `run_routine(…, dry=True)` → the preview; `add` on a run; `skipped` in the answer | `backend/lastseen/events.py`, `POST /api/routines/{id}/run?dry=1` (200) in `api.py`, `RunIn.add` |
| `open_events()` | `backend/lastseen/events.py`, `GET /api/events/open` (before `/api/events/{id}`) |
| `routine_view`: rows `now`, `now_phrase`, `last_seen_ago`; rhythm; `suggested_additions` (≥ 3 of the last 5 runs) | `backend/lastseen/events.py` |
| `event_suggestions`: `around` (median local time of the runs near now) | `backend/lastseen/events.py` |
| Quick event: the routine stays when "with …" names things (its moves plus those, to the routine's place), `moves` and `forgot` in the preview, apply through `create_event` with the routine's id | `backend/lastseen/quick.py` |
| `pack(…, everything=)`: `items` or `?all=1` | `backend/lastseen/lists.py`, `api.py` |
| `unpack(lid, {items, to})`: one `_write_sightings` commit `unpacked: Passport ← Bag`; the place before is the newest live sighting outside the list's place | `backend/lastseen/lists.py`, `POST /api/lists/{id}/unpack` (`UnpackIn`) |
| Verb `unpacked` (and `undo unpacked`) → `move` | `backend/lastseen/worldrepo.py` (`KIND_BY_VERB`) |
| Diary: "You took Passport out of the bag and put it back at …" | `backend/lastseen/history.py` (`describe`) |
| `wear_streak` (days in a row with a wear or an outfit) | `backend/lastseen/wardrobe.py` (reuses `usage.streak`) |
| Pure helpers + vitest: run sheet rows (ticked → skip), "Not coming with you" lines, rhythm line ("3 weeks in a row · usually Tue, Thu"), out-card tone and words, wardrobe nudge time, routine chip order | `web/src/lib/routines.ts` |
| Number clamps for categories, with validity | `web/src/lib/numbers.ts` |
| Run sheet: rows pre-ticked with now → to, Not coming with you (Add / It's fine), Go; re-previews after Add | `web/src/components/RunSheet.tsx` (027's `Sheet`) |
| Long press for "go without checking" | `web/src/lib/longPress.ts` (a hook) |
| Today: Usually now card, routine chips by habit, Out card (Back home / They stay there, localStorage in try/catch), wardrobe nudge | `web/src/pages/Today.tsx` |
| Events: Go… (sheet), Edit routine sheet, 8-week strip, Suggested additions | `web/src/pages/Events.tsx`, `web/src/components/RoutineEditor.tsx` |
| Lists: whole-row labels, ›, ×, ⋯ Edit/Delete, Pack ticked, Tick all, Mark all behind a confirm, Unpack with a place picker, sticky footer; `run` returns a boolean | `web/src/pages/Lists.tsx` |
| Wardrobe: sticky bar with When (Today/Yesterday) and an inline outfit name, What to wear first on phones, streak tile, selection cleared on tab change | `web/src/pages/Wardrobe.tsx` |
| Categories: Slot and Wash after under Clothing, validity, ⋯ Rename / Move under… / Delete, cards below 560 px | `web/src/pages/Categories.tsx` |
| Organise duplicates: Keep “a”, archive the other, Swap, both places | `web/src/pages/Organise.tsx` |
| Styles | `web/src/styles/pages.css` |

## Decisions
- **A critical thing warns only when it travels.** "Critical" means "it matters if it's lost", not "take it
  everywhere": warning about the passport on every gym trip would teach you to ignore the block. A critical thing is
  listed when some earlier event (not a way back) took it out. House keys and the car key fob qualify in the sample;
  the passport doesn't.
- **Away is not missing.** A thing whose likeliest place is a virtual place (the bag, the car, the office) is already
  out of the house or with you, so the guard says nothing about it. Neither does it about a thing already under where
  the run sends things.
- **The guard is advice, not a gate.** It never blocks Go. **It's fine** only hides a line for this run; nothing is
  written, so there's nothing to undo and nothing in git.
- **"They stay there" is per device.** The card is a nudge, so dismissing it is a localStorage entry (read and written
  in try/catch, so a private window still works). The event stays open on the server and the Events timeline still
  offers Bring back. An entry for an event that's no longer open is dropped.
- **Unpack goes back where it was before the bag**: the newest live sighting of the thing outside the list's place
  (deleted places skipped). It's an ordinary sighting commit, so the locator, History and Undo need nothing new.
- **Typed trips keep their routine.** "going to the gym with water bottle" means the Gym routine plus the water bottle,
  so the routine's id is on the event and the rhythm counts it. Extra things go to the routine's place (or the place
  typed). The preview lists exactly what applying moves.
- **Rhythm is counting, in local weeks.** ISO weeks of the machine's local calendar; this week counts even before its
  first run (the streak then starts last week), like the use streak (016).

## Deviations
Against the iteration-5 plan (plan-draft, slice 032):
- **Critical warns only when it travels.** The plan listed every critical thing that isn't coming. That would put the
  passport in "Not coming with you" on every gym trip, so a critical thing is listed only when an earlier event (not a
  way back) took it out (see Decisions).
- **"On a list" means a list that packs into the trip's place** (or a place in it), not into any place a move goes. "Office
  by car" puts the wallet in the bag; that doesn't make the Travel list (which packs into the bag) say the passport is missing.
- **"Away" is any virtual place**, not only a bag: the car, the office and the gym are just as far from the key bowl.
- **Usual companions need at least 2 runs** (`min_runs`): on a routine run once, everything it took is "100%".
- **A run also takes `add`** (things that come this time only, to the routine's place), so **Add** in the sheet has
  something to send; the dry run takes the same body and answers what it would do with it. Both answers list `skipped`.
- **Phrases in the preview, the Out card and the guard are full phrases** ("Key bowl of the entry table, Hall"); a routine
  row's `to_phrase` stays the short path it was in 021, and the new `now_phrase` is the full phrase.
- **List rows gain `unpack_to`** (where it was before the bag), so Unpack's place picker starts on the right place.
- **Rhythm and streaks are computed on the server**: `routine_rhythm` (with `usual_days` for "usually Tue, Thu"),
  `around` on `/api/events/suggest` for "Tue around 18:15", and `wear_streak` on `/api/wardrobe` (it reuses
  `usage.streak` over days with a wear or an outfit).
- **Earlier tests changed with the behaviour:** SC-018-03/04/05 and two undo tests pack with `everything=True`;
  SC-021-06's "off to the office with wallet and house keys" now keeps the Office by car routine (5 things);
  SC-021-08 expects `around` in a suggestion.
- **The quick preview's `forgot` has chips**: "+ Gym card" adds “… and gym card” to what you typed
  (`lib/quicklog.addTaken`), so the preview and what's applied stay the same thing. The summary of a typed trip with a
  routine now shows even when "with …" named things.
- **"Go without checking" is also in the routine card's ⋯ menu**, so it doesn't need a long press (keyboard, mouse).
- **The Wardrobe's When (Today / Yesterday) applies to Washed too.** The outfit name was already a `PromptDialog` (027);
  it's now a field in the bar. "Not today" hides the clothes nudge for the day (localStorage, try/catch).
- **Deleting a category that isn't empty says what's in it** in the dialog: "Tops isn't empty: move its 4 things first."
  (the API's sentence got plurals and the name).
- **Unpack refuses more**: a thing that isn't in the list's place (`not_packed`), a `to` inside the list's place, Home, and a
  thing with no earlier place and no `to` (`no_earlier_place`). It's checked and written under the world lock.
- **No new projection table or column**, so `SCHEMA_VERSION` stays; `unpacked` (and `undo unpacked`) are in `KIND_BY_VERB`.
- **New files the plan didn't list:** `web/src/components/RoutineEditor.tsx`, `web/src/lib/routines.ts`,
  `web/src/lib/numbers.ts`, `web/src/lib/longPress.ts` (with vitest for the pure ones). The backend tests are in one file,
  `backend/tests/test_routines_lists.py`, not spread over three; `history.py` got the diary sentence.
- **Four more scenarios** than the plan: SC-032-13 (Usually now), SC-032-14 (outfit streak), and two manual ones (SC-032-15
  the Out card and nudge, SC-032-16 wardrobe, categories and organise on a phone).
- **Found in verification:** a list or routine that still held an archived thing couldn't be saved at all (× on a list row,
  Edit routine and "Suggested additions" send the whole thing back, and `_item` refused the archived id with 404). An
  archived thing that is already on the list or routine may now stay on it (rows and runs still skip it); a new one is
  still refused (SC-032-17). The run sheet sends `add` only for ticked things (the server lets `add` win over `skip`, so an
  added thing you unticked used to go anyway), an Add the dry run refuses is taken back with a toast instead of failing
  silently and then failing Go, and Edit routine can clear the routine's place (`place: null`).
- **Not checked in a browser in this slice** (another session owned it): the manual scenarios SC-032-11, -12, -15 and -16
  are T10 [HAND].

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- SC-032-18 (new): unticking House keys (critical) in the run sheet said nothing, because the leaving guard only looks at things the routine doesn't take. Dry-run rows now carry `critical`, and an unticked critical row says "Critical: it stays at home".
- SC-032-19 (new): straight after running Office by car, Today offered "Usually now: Office by car · Sat around 04:36, 1×": the run that had just happened counted as the habit. `event_suggestions` counts only runs on earlier days. The SC-021-08 test asked at a time that could fall on the same day as one of its two runs (depending on the clock), so it now runs the routine one and two weeks before and asks half an hour after the slot.
- The routine cards keep "last 2 d ago" on one line, and Items keeps "21 d ago" and "worn 2 d ago" whole (they broke between "2 d" and "ago").
- Organise › Not used for 60+ days: clothes say "never worn" / "last worn …" and offer **Wore it today** (a wear) instead of "Used it today" (a use).
