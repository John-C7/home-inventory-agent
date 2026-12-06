# 030: Find tells the truth, and answers "what's in the bag?"

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T8)   **Date:** 2026-10-02
**Depends on:** 003 (sightings and checks), 004 (search), 005 (locator), 016/017 (uses and wears), 018 (lists),
023 (place view), 027 (components, Show git details), 028 (sentences, undo), 029 (pickers, Add “x”), 040 (B-03 typed edits, B-15, B-16)

## Why
Find is the first screen and the one you open when something is missing, so it has to be right:
- You search "umbrella", tap **Checked — not there** on Coat hooks, and the card still says **Location:
  Coat hooks, Hall** in big letters, with a **check first** badge on the place you just ruled out. Lists says
  AirPods Pro is "already there" in the bag you just checked, Items says "In your bag", and the Bag's page
  says 18%. Three screens disagree about one fact.
- You wore the black chinos yesterday, but Items, Find and the Not-seen tile say "last seen 21 d ago", so
  the dates look broken and you stop trusting them. Organise and the tile even count them differently.
- "where are my keys" shows House keys, Car key fob and a Screwdriver set. "things in the bag" shows tennis
  balls, while the bag holds your wallet, AirPods and the MacBook charger.
- The Find landing shows example chips from the sample home ("passport", "watch") even in your own home, the
  "Nothing matches" box has no next step except "Add", and the "Latest changes" rows are plain text.
- Enter could open the top answer for the half-typed query, and the search was lost after opening a result.
- The best answer spends a row on `commit c9f5072 · blob 96fa921`: useful proof, but not the answer.
- There's no way to keep the five things you look for every day one tap away.

## What you get
**A "not there" changes the answer.** After **Checked — not there** on Coat hooks the card's big line is the
next likely place, and under it: "Not at Coat hooks, Hall (you checked just now)". The likely list doesn't
give **check first** to a place you checked in the last 24 hours; the first place you haven't checked gets it,
and "Next to try: In the car → Somewhere else" lists the rest of the search order. When every place has been
ruled out, the card says so and offers **Help me find it** (it opens the check dialog until Lost mode, 033,
lands). The same fact shows everywhere: Lists shows "not found in your bag · checked 7 h ago" with the box
unticked, so **Pack** puts it back on the list.

**Wearing or using a thing counts.** "Last seen 21 d ago · worn yesterday" on the answer card, the thing's
page, Items and Organise. Items sorts "Last seen" by the newer of the two. A thing you used or wore in the
last 14 days isn't "not seen for 14+ days", and the tile on Find and the list in Organise always agree.

**Ask about a place.** "things in the bag", "what's in the wardrobe", "on the desk", or just "bag", answers
with a place card first: "In your bag · 4 things", each thing with how long ago it was seen there and how
likely it's still there ("checked, not there" when you ruled it out), and **Open place →**. "chargers in the
bag" shows the place card and the chargers. A bare place name still shows things whose own name matches it,
and things at other places with the same word ("shelf": the TV unit's empty shelf, and what's on the top shelves).

**Better matches.** Weak matches are dropped: a result needs at least 60% of the best result's score, so
"keys" no longer shows the screwdriver set (its category merely lists "allen key"). A category name still
finds everything in it ("chargers" finds the power bank). At most 8 results.

**Find picks up where you left it.** The query is in the address (`#/?q=charger`), so Back from a thing
shows the same results. Enter always opens the best answer for exactly what's typed: if the results are
still on their way, it asks once more and opens that. While new results load, the old ones fade.

**No dead ends.** "Nothing matches “snorkel”" offers **Add “snorkel” as a new item**, **Log where it is now**
(the log dialog opens with "snorkel" in its "Or type it" line) and "Did you mean" links.

**Your own things on the landing page.** Under the search box: your **Pinned** things, then **Recent** ones
(the last 8 you saw or used), each a chip with where it is. The sample examples appear only while you track
nothing. Focus the empty box to see your last 5 searches (kept in this browser only; "Clear" forgets them).
The feed is **Latest changes**: each row is a sentence ("You saw House keys at the key bowl of the entry
table, Hall · 2 h ago") that opens the thing, or the change in History when it touched several things. The
short commit id shows only with *Show git details* on.

**Pin a thing.** A ☆ in the answer card's header and on the thing's page pins it (★). Pinning is one
catalogue commit, `item: pin House keys` ("You pinned House keys" in History); a message with Undo unpins it.

**Proof, when you want it.** The answer card's Version row is gone. With *Show git details* on, a small
"Saved as c9f5072" disclosure at the bottom of the card shows the commit and blob, and the hash is in the
tooltip of **History →**. The card's accessible description says what the card shows, in one sentence ("Most likely: In the car. Not at
Coat hooks, Hall (you checked just now). Last seen 10 d ago at Coat hooks, Hall."), without the commit.

## API
| Call | What |
|---|---|
| `GET /api/search?q=&limit=8` | `limit` defaults to 8 (at most 50). Results under 0.6 × the top score are dropped (`SEARCH_RELATIVE_CUTOFF`). Only the top result has `previous`; the others have `[]`. Each result has `checked_not_at` and `last_touched`. A place question adds `place` (below), and then results are scored on the words that aren't the place ("chargers" in "chargers in the bag"); with no such words, `results` is `[]`. A bare place name ("bag") adds `place` and keeps results whose own name, brand, category, … match, plus things at other places with the same word ("shelf": the things on the top shelves), not the things the place card already lists |
| `place` | `{id, kind, name, phrase, href: "#/place/<id>", count, items: [{id, name, at, ago, p_here, where, checked_not_here_at}], more}`: things last seen in the place or inside it, newest first, at most 12 (`more` says how many weren't listed) |
| `GET /api/items/{id}`, `GET /api/items`, search results | `checked_not_at: [{location, phrase, at}]`: live checks newer than the last sighting, one per place, newest first. `last_touched: {at, kind: "used" \| "worn", ago} \| null`: the newest live use (a wear or an outfit is `worn`) when it's newer than the last sighting. Items also have `pinned` (`true` or `null`) |
| `PATCH /api/items/{id}` | `{pinned: true}` writes `item: pin <name>` (kind `catalogue`), `{pinned: false}` writes `item: unpin <name>`. `pinned` must be a boolean (422 otherwise). The YAML file has `pinned: true` after `importance` only while it's pinned |
| `GET /api/lists/{id}` | a row with a live check newer than its last sighting, at the list's target or a place inside it that holds where it was last seen (the bag, or its front pocket when it was in the front pocket), has `at_target: false` and `not_found_at_target: {at}` |
| `GET /api/summary` | also `pinned` (item views), `recent_items` (the last 8 distinct live things by the newer of last seen and last use: `{id, name, garment, location, at, ago, touched: "seen" \| "used" \| "worn"}`). `commits` comes from the commit index. Each `recent` row has `sentence`, `items`, `kind` and `href`: `#/item/<id>` when it touched one thing (not an event), else `#/history?commit=<sha>` |

## Scenarios

### SC-030-01 Place question returns a place card
Given the sample home
When  `GET /api/search?q=things in the bag`
Then  `place.id == "bag"`, `place.href == "#/place/bag"`, `place.items` includes AirPods Pro, MacBook charger and
      Wallet, and `results == []`
And   `q=what's in the wardrobe` gives `place.id` of the Wardrobe (the zone in Room 1)
And   `q=chargers in the bag` gives the bag's place card and results that are all chargers
And   `q=shelf` gives the TV unit's Shelf card and, as results, the things on the other shelves; `q=bag` doesn't
      repeat the bag's things as results

### SC-030-02 Relative score cutoff
Given the sample home
When  `GET /api/search?q=where are my keys`
Then  the results contain House keys and Car key fob and not Screwdriver set, and every result's score is at
      least 0.6 × the top score
And   `q=chargers` still finds every thing in Chargers & cables (SC-004-04), and only the top result has `previous`

### SC-030-03 checked_not_at reflects newer checks only
Given Umbrella last seen at the coat hooks, then checked: not at the coat hooks
When  `GET /api/items/umbrella`
Then  `checked_not_at == [{location: "hall-coat-hooks", phrase: "Coat hooks, Hall", at: …}]`, and its search result says the same
And   after a new sighting at the coat hooks, `checked_not_at == []`; an undone check doesn't count either

### SC-030-04 Lists agree with a newer negative check
Given AirPods Pro last seen in the bag and then "checked: AirPods Pro not at Bag" (the sample home)
When  `GET /api/lists/leaving-the-house`
Then  the AirPods row has `at_target == false` and `not_found_at_target.at` set, and `ready` doesn't count it
And   after a new sighting in the bag the row is at the target again
And   a check of another spot inside the target doesn't count: with a list for the Desk and a cable last seen on its
      top shelf, "not in the drawer" leaves the row at the target (and the Desk's place card without "checked, not
      there"); "not at the Desk" takes it off

### SC-030-05 A wear counts as touch evidence everywhere
Given Black chinos last seen 21 days ago and worn yesterday
When  `GET /api/items/black-chinos`
Then  `last_touched.kind == "worn"` and `last_touched.at` is yesterday's wear
And   Black chinos is not in `organise.stale`, and `summary.stale == len(organise.stale)`
And   a thing that was seen after its last use has `last_touched == null`

### SC-030-06 Pinning is a catalogue commit
Given `PATCH /api/items/house-keys {pinned: true}`
Then  HEAD advances by one commit, `item: pin House keys`, of kind `catalogue`, and History says "You pinned House keys"
And   `summary.pinned` lists House keys, `items/house-keys.yaml` has `pinned: true` right after `importance`, and
      the YAML of every unpinned thing has no `pinned` key
And   `{pinned: false}` writes `item: unpin House keys` and removes the key; `{pinned: "yes"}` is 422 and writes nothing
And   a name with brackets is kept whole: pinning "Umbrella (big)" reads "You pinned Umbrella (big)"
And   `World.rebuild()` reproduces `Store.snapshot()`

### SC-030-07 Recent items
Given sightings and uses across 10 things, one of them archived
When  `GET /api/summary`
Then  `recent_items` has at most 8 distinct, non-archived things, newest first by the newer of last seen and
      last use, and each has `at`, `ago` and `touched`

### SC-030-08 Feed rows are linkable sentences
Given a sighting of one thing and a routine run (an event)
When  `GET /api/summary`
Then  their `recent` rows have a `sentence`, the sighting's `href` is `#/item/<id>` and the event's is
      `#/history?commit=<sha>`
And   `summary.commits` equals the number of commits in the world repo

### SC-030-09 Answer card after ruling a place out (manual)
Given Umbrella on Find, and **Checked — not there** → Coat hooks, Hall
Then  the card's big line becomes the next likely place, "Not at Coat hooks, Hall (you checked just now)" shows
      under it, Coat hooks has no **check first** badge, and "Next to try" lists the rest of the order
And   with every place ruled out, the card says so and **Help me find it** opens the check dialog

### SC-030-10 Find dead ends removed (manual)
Given q = "snorkel" with no match
Then  **Add “snorkel” as a new item** opens the Add dialog with the name filled in, and **Log where it is now**
      opens the log dialog with "snorkel" in its "Or type it" line
And   given q = "charger", when a result is opened and Back pressed, the query and the results are back

### SC-030-11 The answer card's words
Given a result's likely places, search order, checks and uses (`web/src/lib/answer.ts`)
When  the card is put together
Then  the heading is the likeliest place that isn't Somewhere else or checked in the last 24 h, **check first**
      goes to the first place in the search order not checked in the last 24 h, "Next to try" lists the rest,
      "everything ruled out" is true only when every real place was checked, "Last seen 21 d ago · worn
      yesterday" is the combined line, and the accessible description says the same as the card (vitest)

### SC-030-12 Recent searches
Given searches typed on Find (`web/src/lib/recentSearches.ts`)
When  they are remembered
Then  the last 5 distinct ones are kept, newest first, ignoring case and spacing, an empty query isn't kept,
      and a browser that refuses storage still works (vitest)

### SC-030-13 Place questions don't swallow item questions
Given `search.place_query` (pure) and the sample home's places
When  the query is "where are my keys", "plug in adapter", "what's at home", "somewhere else" or "bag tag"
Then  it's not a place question; "desk" is the Desk (bare), "things on the desk" is the Desk with no other words,
      and "chargers in the bag" is the Bag with "chargers" left over

### SC-030-14 Find's landing page on a phone (manual)
Given Find at 375 px in light and dark themes, with two things pinned
Then  Pinned and Recent chips wrap without sideways scroll and are 44 px tall on touch, focusing the empty box
      shows the last searches with **Clear**, and each Latest-changes row opens the thing or the change

### SC-030-15 A thing that matches only some of the words isn't the answer
Given the sample home and the query "snorkel kit" ("kit" is the start of the Water bottle's category, Kitchen & bottles)
When  `GET /api/search?q=snorkel kit`
Then  the Water bottle comes back with `partial: true`, and Find shows "Nothing matches “snorkel kit”" with
      **Add “snorkel kit” as a new item** first and the Water bottle under "Matches some of your words", not as the answer
And   "steve madden watch" and "keys" come back with `partial: false`
