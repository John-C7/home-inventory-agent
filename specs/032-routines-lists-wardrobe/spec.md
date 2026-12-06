# 032: Routines, lists and the wardrobe you can trust on the way out

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T10)   **Date:** 2026-10-02
**Depends on:** 016 (uses), 017 (wardrobe), 018 (lists), 021 (events, routines), 027 (components, sheets, tokens),
028 (Undo), 029 (pickers), 030 (truthful answers), 040 (B-03 typed edits, B-07 routine in the event's commit, B-08 Bring back)

## Why
Leaving the house is when lastseen should help most, and in iteration 4 it got in the way:
- A routine chip on Today ("Gym · 3") committed straight away: no look at what it moves, no way to leave the
  headphones at home (the API's `skip` was never sent), and its contents were only in a tooltip phones don't show.
- Chips were in the order you created them, although lastseen knows you go to the gym on Tuesday evenings.
- After "Gym" nothing said you were still out with three things in the gym bag. The way back was a button buried
  in the Events timeline, and things left "at the gym" for days made "where's my water bottle?" wrong.
- Nothing noticed that you usually take the gym card, or that the house keys stayed in the key bowl.
- On Lists, the checkbox was 13 px, tapping a name opened the item instead of ticking it, and **Pack all 5** with
  nothing ticked said the house keys were in the bag when you never touched them: the worst thing this app can do.
  A failed pack still cleared your ticks. Packed rows couldn't be unticked, items couldn't be removed and a list
  couldn't be renamed or pointed at another bag.
- On a phone the Wardrobe's "Wore today" bar scrolled away while you ticked clothes, the most useful panel ("What to
  wear") was 2000 px down, and you couldn't log yesterday's outfit.
- Categories couldn't set a wardrobe slot or "wash after", and the table was 647 px wide on a 375 px screen.

## What you get
**A look before you go.** Tapping a routine (Today's chips, the Events card's **Go…**) opens a sheet, "Gym · 3 things".
Every thing is ticked and says where it is now and where it's going: "Water bottle · now in your bag, 9 h ago →
At the gym". Untick what stays at home. A yellow **Not coming with you** block lists what you'd probably miss:
- a critical thing that has gone out with you before (house keys, car key fob), but not the passport for the gym;
- a thing that came on at least 3 of the last 5 runs of this routine ("usually comes, 3 of 5");
- a thing on a list that packs into where you're going.

Each says where it probably is ("Key bowl of the entry table, Hall · 82%") with **Add** (it comes on this run) and
**It's fine** (hide it this time). **Go** writes one commit with Undo and says "Gym: 2 moved, 1 already there".
Pressing and holding a chip goes without the sheet (the toast still has Undo).

**Usually now.** Today ranks routines by how often you run them at this time of the week. The top one, if you've run it
at this time before, is a card: "Usually now · Gym · Tue around 18:15, 6×" with **Go…**.

**You're out.** While a trip from the last 72 hours still has things away, Today shows "Out: Gym since 18:05 ·
3 things away" with **Back home** (brings them back, with Undo) and **They stay there** (hides the card on this
device). After 12 hours the card turns amber: "Still out from Gym (20 h)".

**Rhythm without guilt.** A routine card has an 8-week strip and "3 weeks in a row · usually Tue, Thu". The Wardrobe
has "Logged outfits 4 days in a row". A missed week never shows in red.

**Routines you can edit.** **Edit** opens a sheet with the name, where things go, and the things (add with the item
picker, × to remove). "Suggested additions: Gym card came on 3 of the last 5 runs [Add]" sits under the rows.

**Typed trips are routines plus.** "going to the gym with water bottle" previews the Gym routine's things plus the
water bottle, and says what you usually also take: "You usually also take Gym card".

**Lists for one hand.** A row is 48 px and tapping anywhere on it ticks it (a 22 px box). The thing's page is a
trailing **›**. **Pack ticked (2)** is the one primary button, **Tick all** a link, and **Mark all 5 as packed** is
behind a confirm that lists the critical things you haven't ticked. Ticks and a typed name survive a failed write.
A packed row has **Unpack**: it goes back where it was before the bag (or where you say). Each row has **×**
(remove from the list), the ⋯ menu has **Edit** (name and where it packs into) and **Delete**, and a footer stays
at the bottom of a long list: "Ready 3/5 · Pack ticked (2)".

**A wardrobe on a phone.** "What to wear" comes first on a phone. The selection bar sticks to the bottom of the
screen, with **When: Today / Yesterday**, and saving an outfit asks for its name in the bar. Switching tabs clears
the selection. After 10:00, Today asks "What are you wearing?" with the usual suggestion when nothing's logged yet.

**Categories with all their settings.** Clothing categories have **Slot** (top, bottom, outer layer, shoes, extra, or
as its parent) and **Wash after (wears)**. Out-of-range numbers show as invalid and are saved as the nearest allowed
value. Each row's ⋯ has **Rename**, **Move under…** and **Delete** (which says why it can't: "Move its 4 items and
1 subcategory first"). Below 560 px each category is a card that opens.

**Organise duplicates.** "Keep “House keys”, archive the other" shows both things' places, with **Swap** to keep the
other one.

## API
| Call | What |
|---|---|
| `POST /api/routines/{id}/run?dry=1` | Body as a run (`skip`, `add`, `at`). Writes nothing (HEAD unchanged), answers 200 `{routine, title, place, place_phrase, moves: [{item, name, from, from_phrase, to, to_phrase, already_there}], missing, skipped: [{id, name}]}` |
| `POST /api/routines/{id}/run` | also takes `add: [ids]` (things that come on this run only, to the routine's place). `skip` leaves things where they are. Answers the event with `moved`, `already_there` and `skipped` |
| `missing` (the leaving guard) | `[{item, name, likely_place, phrase, p, reason, share?, list?}]`, `reason` is `critical`, `usually comes` or `on list <name>`. A thing is listed when it isn't in the moves, isn't archived, has been seen, its likeliest place isn't under where the moves go and isn't away (a virtual place), and it is critical and has gone out in an event before, or it came on ≥ 60% of the last 5 runs of this routine (and at least 2 of them), or it is on a list that packs into the trip's place (or a place in it) |
| `GET /api/events/open` | Trips from the last 72 h that still have things away, newest first: `[{id, title, at, hours, routine, routine_name, place_phrase, away: [{item, name, phrase}]}]`. Undone events, ways back and trips already brought back aren't listed |
| `GET /api/routines` | rows gain `now`, `now_phrase`, `last_seen_ago`; each routine gains `per_week` (runs in the last 28 days ÷ 4), `streak_weeks` (ISO weeks in a row with a run, ending this week or last), `last_8_weeks` (8 counts, oldest first, this week last), `usual_days` (weekdays with ≥ 2 runs in those 8 weeks) and `suggested_additions: [{item, count, of}]` (things on ≥ 3 of the last 5 runs that the routine doesn't have) |
| `GET /api/events/suggest` | each routine also has `around` ("18:15", the median local time of its runs near now) |
| `POST /api/quick` (event) | the preview has `moves` and `forgot` (the leaving guard's `missing`); a matched routine is kept when "with …" names things: its things plus those. Applying records one event with the routine's id |
| `GET /api/lists` | a row in the list's place has `unpack_to: {id, phrase}`, where Unpack puts it back by default |
| `POST /api/lists/{id}/pack` | `items` is required (422 `validation_error`, nothing written). `?all=1` packs every row that isn't there yet |
| `POST /api/lists/{id}/unpack` | `{items, to?}`. Each thing goes to `to`, or back to the last place it was seen before it went into the list's place. One commit `unpacked: Passport ← Bag` (`unpacked: 3 items ← Bag`), kind `move`, undoable. 422 `not_on_list`, `not_packed` (it isn't in the bag), `no_earlier_place` (say where), `too_vague`; 409 `no_target` |
| `GET /api/wardrobe` | also `wear_streak`: days in a row (ending today, or yesterday when today has none yet) with a wear or an outfit logged |
| History | "You took Passport out of the bag and put it back at Drawer 1 of the desk, Room 1" |

## Scenarios

### SC-032-01 Dry-run routine writes nothing
Given the sample's Gym routine with 3 things
When  `POST /api/routines/gym/run?dry=1`
Then  200, HEAD is unchanged, and `moves` lists the 3 things with `from_phrase`, `to_phrase` and `already_there`

### SC-032-02 Skip leaves things where they are
Given the Gym routine
When  it runs with `skip: ["sony-wh-1000xm5-headphones"]`
Then  the commit moves 2 things, its body has no headphones line, the headphones' `last_seen` is unchanged, and the
      answer says `moved` 2 and lists the headphones under `skipped`

### SC-032-03 Leaving guard: a critical thing isn't coming
Given House keys (critical, gone out on earlier office runs) likely at the Hall key bowl, and "Office by car" edited not to take them
When  its dry run
Then  `missing` has House keys with reason `critical` and phrase "Key bowl of the entry table, Hall", and not the
      passport (critical, but it never went out); `add: ["house-keys"]` takes them off `missing` and onto `moves`

### SC-032-04 Leaving guard: what usually comes
Given 5 past Gym runs where the Gym card came on 3 and a towel on 2
When  a dry run without either
Then  `missing` has Gym card (reason `usually comes`, `share` 0.6) and not the towel; and `usual_companions` (pure)
      needs 60% of the last 5 runs and at least 2 runs

### SC-032-05 Quick preview warns what you forgot
Given those Gym runs
When  `POST /api/quick {text: "going to the gym with water bottle"}`
Then  the preview keeps the Gym routine, its `item_ids` are the routine's things plus the water bottle, `forgot`
      lists Gym card, and nothing is written; applying it records one event with `routine: gym`

### SC-032-06 Open events
Given a Gym run at 18:05 today, not brought back
When  `GET /api/events/open`
Then  it is listed with its things away; after "Bring back", after undoing the run, or for a run from 4 days ago, it isn't

### SC-032-07 Routine rhythm
Given Gym runs in each of the last 3 ISO weeks and none the week before
When  `GET /api/routines`
Then  gym has `streak_weeks` 3, `per_week` over 28 days, `last_8_weeks` of length 8 ending `[…, 0, 1, 1, 1]` and the run's weekday in `usual_days` when it ran on it twice

### SC-032-08 Pack needs an explicit choice
Given the Travel list
When  `POST /api/lists/travel/pack {}`
Then  422 and HEAD is unchanged; `POST /api/lists/travel/pack?all=1 {}` packs every row that isn't there in one commit

### SC-032-09 Unpack returns things to where they were
Given Passport packed from Drawer 1 of the desk into the bag
When  `POST /api/lists/travel/unpack {items: ["passport"]}`
Then  one commit `unpacked: Passport ← Bag` of kind `move` puts Passport back at Drawer 1 of the desk, History says so,
      undoing it puts Passport back in the bag, `to` sends it somewhere else, refusals write nothing, and
      `World.rebuild()` reproduces `Store.snapshot()`

### SC-032-10 Routine rows show where things are now
Given the Gym routine and 5 runs where the Gym card came on 3
When  `GET /api/routines`
Then  each row has `now_phrase` and `last_seen_ago`, and `suggested_additions` lists the Gym card (3 of 5)

### SC-032-11 Packing with one hand (manual)
Given Lists at 375 px in light and dark themes
When  tapping anywhere on two rows, then **Pack ticked (2)**, then **Unpack** on a packed row
Then  each tap toggles the tick (48 px rows, no horizontal scroll), the pack writes one commit with an Undo toast, a
      failed pack keeps the ticks, and Unpack offers where it was before as the default

### SC-032-12 Run sheet on Today (manual)
Given the Gym chip tapped on a phone
When  the sheet opens
Then  it lists the 3 things with where they are now and a **Not coming with you** block; unticking one and pressing
      **Go** moves 2 and the toast has Undo; Esc or × closes the sheet without writing

### SC-032-13 Usually now
Given Gym runs on this weekday around this time in each of the last 3 weeks
When  `GET /api/events/suggest`
Then  gym comes first with `usual` 3 and `around` the median of those runs' local times

### SC-032-14 Outfit streak
Given wears logged today, yesterday and the day before, and none the day before that
When  `GET /api/wardrobe`
Then  `wear_streak` is 3; with nothing logged today yet it counts back from yesterday

### SC-032-15 Out card and nudges (manual)
Given a Gym run at 18:05 and nothing worn logged today after 10:00
When  Today opens
Then  "Out: Gym since 18:05 · 3 things away" shows above the quick log with **Back home** and **They stay there**
      (which hides it on this device), it turns amber after 12 h, and "What are you wearing?" offers the usual outfit

### SC-032-16 Wardrobe, Categories and Organise on a phone (manual)
Given 375 px in light and dark themes
When  ticking clothes and scrolling, picking **Yesterday**, saving an outfit, and opening Categories and Organise
Then  the bar stays at the bottom above the tab bar, the wear is logged for yesterday, the outfit name is asked in the
      bar (no window.prompt), Categories are cards with Slot and Wash after under Clothing, 250% shows as invalid and is
      saved as 100%, and a duplicate says which one is kept and where each one is

### SC-032-17 Editing keeps an archived thing that was already there
Given Passport on the Travel list and the water bottle on the Gym routine, both archived since
When  × takes another thing off the list (the list goes back with Passport on it), or Add puts a suggested thing on the routine
Then  both save (rows still hide the archived things), and an archived thing that wasn't on the list or routine before is refused


### SC-032-18 Unticking a critical thing says it stays at home
Given the sample's "Office by car" routine, which takes House keys (critical) and the AirPods Pro
When  its dry run
Then  each row says whether it's `critical`: House keys `true`, AirPods Pro `false`; in the run sheet an unticked
      critical row says "Critical: it stays at home" in the warning colour, and ticking it again takes the words away

### SC-032-19 A run today isn't a habit yet
Given the Gym routine run on this weekday around this time in each of the last 3 weeks, and "Errands" run just now
When  `GET /api/events/suggest`
Then  gym still comes first with `usual` 3, and Errands has `usual` 0: Today doesn't offer "Usually now: Errands"
      straight after you ran it (only runs on earlier days count)
