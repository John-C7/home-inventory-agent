# 030 plan: Find and the answer card tell the truth

| Piece | Where |
|---|---|
| `place_query(q, places)`: a place question or a bare place name → `PlaceQuery(place, residual, bare)` or `None` (pure, + SC-030-13) | `backend/lastseen/search.py` |
| `SEARCH_RELATIVE_CUTOFF = 0.6` in `score()`; category names and category keywords are separate fields (`category` 2.0, `keywords` 1.5); "are", "was", "were", "do", "does" are stop words | `backend/lastseen/search.py` |
| `search()`: default limit 8, `place` card, residual-only scoring, `previous` for the top hit only, `checked_not_at` and `last_touched` on results | `backend/lastseen/service.py` |
| `place_items(lid)`: things last seen in a place or inside it, newest first, with `p_here` (shared by the place card and `place_view`) | `backend/lastseen/placeview.py` |
| `item_view` gains `checked_not_at`, `last_touched`; a `_Evidence` prefetch (live checks + last use per thing, two queries) so `list_items`/`organise`/`summary` don't query per thing | `backend/lastseen/service.py`, `backend/lastseen/store.py` (`live_checks`, `last_uses`) |
| `pinned`: `ITEM_KEYS` after `importance`, `OPTIONAL_ITEM_KEYS` (left out of the YAML while not pinned); `true` or `null` in the projection; `item: pin X` / `item: unpin X` | `backend/lastseen/service.py` |
| `ItemPatch.pinned: StrictBool` | `backend/lastseen/api.py` |
| The diary sentence for pin/unpin, "pin" in the field words | `backend/lastseen/history.py` |
| Lists: `at_target` false and `not_found_at_target` after a newer check at the target | `backend/lastseen/lists.py` |
| `summary()`: `pinned`, `recent_items`, `commits` from the index (B-16), `href` on `recent` rows | `backend/lastseen/service.py` |
| `ago_words(at, now)`: "just now", "5 min ago", "3 h ago", "21 d ago" (the web's `ago`) | `backend/lastseen/util.py` |
| `SCHEMA_VERSION` 5: item documents in the projection gain `pinned` | `backend/lastseen/store.py` |
| Types: `checked_not_at`, `last_touched`, `pinned`, `PlaceAnswer`, `RecentItem`, `Commit.href` | `web/src/types.ts` |
| The card's words (+ test, SC-030-11): heading place, ruled-out line, next to try, check first, combined last-seen line | `web/src/lib/answer.ts` |
| Recent searches in `localStorage`, wrapped in try/catch (+ test, SC-030-12) | `web/src/lib/recentSearches.ts` |
| AnswerCard: heading, "Not at …", Next to try, Help me find it, combined line, proof `<details>` in git mode, `aria-description`, ☆ pin | `web/src/components/AnswerCard.tsx` |
| `<PinToggle>`: ☆/★ with Undo | `web/src/components/PinToggle.tsx` |
| PlaceAnswerCard | `web/src/components/PlaceAnswerCard.tsx` |
| LikelyBars: `checked` → "check first" on the first unchecked place, "checked" on ruled-out rows, bars animate | `web/src/components/ui.tsx` |
| Find: Enter fetches when stale, Pinned/Recent chips, recent searches, dead-end actions, Latest changes rows link | `web/src/pages/Find.tsx` |
| `openLog(…, {text})`: the log dialog's "Or type it" line filled in | `web/src/app-context.tsx`, `App.tsx`, `components/Dialogs.tsx` |
| ItemPage head ☆, combined line, "Not at …" | `web/src/pages/ItemPage.tsx` |
| Items (rows and cards) and Organise: the combined line; Items sorts by the newer of seen and used | `web/src/pages/Items.tsx`, `web/src/pages/Organise.tsx` |
| Lists: "not found in your bag · checked 7 h ago", unticked | `web/src/pages/Lists.tsx` |
| Styles: place card, proof, ruled-out line, pin toggle, recent searches, bar-flag on phones | `web/src/styles/pages.css`, `components.css` |
| 004 cross-reference: SC-004-05 now answers with a place card | `specs/004-search/spec.md`, `backend/tests/test_search.py` |

## Decisions
- **Checks are read, the locator is left alone.** `locator.py` is the owner's (spec 010). The "not there" facts come
  from the live checks newer than the last sighting (`store._live` skips undone ones), and the card and Lists
  decide from them. The locator's numbers are shown as they are.
- **A place question is recognised before scoring.** `place_query` looks for "(what's|things|stuff …) in/on/inside/at/under
  (the|my|your) <place>", or a query that is a place's name, and matches the place text against each place's
  name, its phrase without its preposition ("In your bag" → "bag") and "<spot> <zone>" with `token_sort_ratio ≥ 85`
  (or `token_set_ratio ≥ 85` when the place text has nothing but the place's words). `home` and `elsewhere` are never
  places here. A tie goes to the place with more things in it, then the bigger place.
- **The cutoff is relative and lives in `score()`**, so the quick log's alternatives follow the same rule.
  Category names became their own field with a higher weight than keywords, so "chargers" (the category's name)
  keeps the power bank at 0.67 of the top, while "keys" (a keyword of Tools) drops the screwdriver set at 0.5.
- **`previous` only for the top hit**: the cards below the first don't show "Before", and it's one git-free query
  per result saved.
- **Touch evidence is a read, not a sighting.** A wear or a use doesn't move `last_seen` (that would be a write
  the user didn't make); `last_touched` carries it, `_stale` keeps its rule (a use in the last 14 days is not
  stale), and Find's tile and Organise both call `_stale`.
- **Pinning is a catalogue edit.** It's a field on the item (one fact per line, `pinned: true` only while pinned,
  so existing files don't change), written with `_write_items` under the lock, and like every catalogue edit it's
  undone by editing it back (the toast's Undo).
- **The schema version goes to 5**: every item document in the projection now has `pinned`, so an older
  database is rebuilt from git once, and `snapshot()` matches `rebuild()`.
- **Recent searches are a per-viewer convenience** in `localStorage` (last 5, try/catch around every read and write).

## Deviations
- **The bag holds Wallet, not Passport.** SC-030-01 in the draft expected Passport in the bag; in the sample home the
  passport is on the wardrobe's top shelf and the bag holds AirPods Pro, MacBook charger, Wallet (and, after 09:15,
  Water bottle). The scenario checks those three. It logs its own "AirPods Pro not at Bag" first, because the sample's
  check is dated 09:30 today and is skipped when the tests run earlier in the day.
- **SC-030-04 uses "Leaving the house".** AirPods Pro is on that list, not on Travel. The test logs the sighting and
  the check itself for the same reason as above.
- **A bare place name keeps the things it names.** The draft said "no residual → results []" for every place query.
  For a question ("things in the bag") that holds. For a bare name ("bag", "car", "tennis club") the results are the
  things whose own words match it (name, brand, other names, model, tags, category, colour), so "car" still finds
  Car key fob. Things that only matched by where they are, or by a category keyword, are left to the place card.
  This replaced SC-004-05 ("desk" listed everything on the desk as results); its test and the 004 spec say so.
- **Category names are a field of their own, weighted 2.0.** With one "category" field at 1.5, the cutoff dropped the
  power bank from "chargers" (0.5 of the top) along with the screwdriver set from "keys", and SC-004-04 broke. Names
  and keywords are now separate (`category` 2.0, `keywords` 1.5); a keyword-only match scores 0.5 and is cut.
- **"are", "was", "were", "do", "does" are stop words.** "where are my keys" scored 0.5 per thing because "are"
  matched nothing, so House keys and Car key fob sat at half score.
- **`place_query` returns `PlaceQuery(place, residual, bare, score)`**, not a tuple: the service needs to know whether
  it was a question or a bare name. Ties go to the place with more things in it, then the bigger kind of place.
- **An event row in the feed opens History**, even when the event moved one thing: it's an outing, and History
  shows everything it did. Any other change of one thing opens the thing.
- **A garment's use is "worn"** even when it was logged with **Used it today** (source `click`), because the button
  says "Wore it today" for clothes. Wears and outfits are "worn" for every thing.
- **`last_touched.ago` is the server's words** ("24 h ago"); the dashboard shows "worn yesterday" from `at` with
  calendar days (`dayWords`), since a wear's time of day doesn't matter.
- **One test file.** The scenarios share the sample home and read best together, so they're in
  `backend/tests/test_find_and_answer.py` (the draft named test_search, test_lists and test_catalogue). SC-004-05's
  test in `test_search.py` changed with it.
- **Two more scenarios.** SC-030-11 (the card's words, `lib/answer.ts`) and SC-030-12 (recent searches,
  `lib/recentSearches.ts`) are vitest tests; SC-030-13 tests `place_query` on its own; SC-030-14 is the landing page
  at 375 px, by hand.
- **"Next to try" shows once something was ruled out.** On an ordinary answer the likely bars already show the
  order; the line appears with the "Not at …" line, where it's the point.
- **"Seen it here" becomes "Found it…" when the last place was ruled out** (on the card and the thing's page): a
  one-tap sighting at the place you just checked would contradict the check.
- **"Help me find it" isn't primary.** The card keeps one primary button (its first action).
- **The badge shows on phones too.** "check first" and "checked" used to be hidden under 560 px; they now sit on the
  label's line.
- **Pickers and the palette understand place answers.** A bare place name no longer lists what's there as results,
  so the item picker lists the place card's things after the best matches (and falls back to its own filter when
  search finds nothing), and the command palette offers "Open the place: In your bag".
- **`place_view` uses the same indexed query** (`items_last_seen_in`, on the `last_location` column) as the place card,
  instead of reading every item; its rows are unchanged (SC-023 tests).
- **Verification fixes (after review).**
  - The card's accessible description is `answerSentence()` in `lib/answer.ts` (SC-030-11), not the API's `answer`.
    The API sentence says "Location: <last place> · … · Version <sha>", which read out a commit id and, after a
    "not there", contradicted the card. The API's `answer` is unchanged (SC-004-01) for other clients.
  - A "not there" counts in Lists and on the place card only when the checked place holds where the thing was last
    seen. Looking in the desk's drawer no longer marks a cable on the desk's top shelf "not found at the Desk"
    (SC-030-04, second test).
  - A bare place name also keeps things at *other* places that share the word. "shelf" matched the TV unit's
    empty Shelf and dropped every thing on the top shelves, a dead end; now those are the results, and only the
    things the place card already lists are left out (SC-030-01).
  - "You pinned …" keeps the whole name: "item: pin Umbrella (big)" read "You pinned Umbrella" (SC-030-06).
  - Lists' "not found …" span used the class `not-found`, which the 404 page also uses (`max-width`, `margin`); it's
    `row-missed` now. The "Saved as…" summary is 44 px tall on touch. The palette says "Open the place: In your bag"
    instead of "Open In your bag".

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- SC-030-15 (new): "snorkel kit" answered with the Water bottle as the big primary card, because "kit" is a prefix of its category "Kitchen & bottles" and half the words matching passed `MIN_COVERAGE`. `search.Hit` now carries `coverage` and each result `partial`; when every result is partial (and there's no place card) Find shows the "Nothing matches" state with Add first and the near misses under "Matches some of your words". Scoring and the cutoff are unchanged.
- The answer card's perforation runs through the punched hole's centre and starts below it (it sat 4 px to the right of the hole and through it).
- On a phone, while you search, the Recent chips are hidden (each took a line of its own and pushed the answer below the fold); Pinned stays. The answer card's star sits in the head's top-right corner instead of wrapping onto a line of its own.
