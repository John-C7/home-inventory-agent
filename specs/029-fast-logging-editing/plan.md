# 029 plan: fast logging and editing

| Piece | Where |
|---|---|
| `ItemIn.location`, `ItemIn.seen_at`; `QuickIn.choices`; `GET /api/locations/recent` | `backend/lastseen/api.py` |
| `create_item` with a place: the item and its first sighting in one commit through `_write_sightings(…, new_items=)` | `backend/lastseen/service.py` |
| `_sighting_fields`: the place and time checks shared by a sighting and a new item's first sighting | `backend/lastseen/service.py` |
| `recent_locations(limit)`: distinct places of live sightings, newest `recorded_at` first | `backend/lastseen/store.py` (a query only: no table, column or index, so `SCHEMA_VERSION` stays) |
| `choices`, `used_today`, `category` on matches, `also` for "+ both", `done` | `backend/lastseen/quick.py` |
| The diary sentence for `item: add X @ place` | `backend/lastseen/history.py` (`describe`) |
| `garment` on search results (for "Wore it today") | `service.search` |
| `matchItem(item, q)` (+ `format.test.ts`, SC-029-07) | `web/src/format.ts` |
| Quick-log choices, "+ both", stale preview, the second Enter (+ test, SC-029-10) | `web/src/lib/quicklog.ts` |
| Suggested places for a picker (+ test, SC-029-11) | `web/src/lib/suggest.ts` |
| `<PlacePicker>`: Combobox + suggestions (likely, recent, the screen's own places) + chips | `web/src/components/PlacePicker.tsx` |
| `<ItemPicker>`: Combobox over your things that asks `/api/search?limit=8` while you type | `web/src/components/ItemPicker.tsx` |
| Combobox: `filter={false}` for options filtered elsewhere, `onQuery` | `web/src/components/ui/Combobox.tsx` |
| `<CategorySelect>` with `path.join(" › ")` labels | `web/src/components/ui/CategorySelect.tsx` |
| `<InlineEdit>`, `<Saved>` | `web/src/components/ui/InlineEdit.tsx` |
| `<ItemActions>` shared by AnswerCard and ItemPage | `web/src/components/ItemActions.tsx` |
| Log dialog: type-it line, item and place pickers, chips; Add dialog: place, category line, add another, currency | `web/src/components/Dialogs.tsx` |
| `openLog(…, {places})`, `openAddItem({name, location})` | `web/src/app-context.tsx`, `App.tsx` |
| QuickLog: choice chips, + both, repeat warning, stale preview, Enter always sends, problems inline, "Add “x”" | `web/src/components/QuickLog.tsx` |
| Find: the quick log as a second row | `web/src/pages/Find.tsx` |
| ItemPage: inline name and brand/model/colour, notes, photo, Saved, ItemActions, Track uses, Back | `web/src/pages/ItemPage.tsx` |
| Items: cards under 560 px, category chips, archived + Restore, count, sort, Moved it…, filters in the URL | `web/src/pages/Items.tsx`, `styles/pages.css` |
| Pickers in PlaceView (Move to…, Put something here), Lists (Packs into, + Add item), Events (Things went to) | `PlaceView.tsx`, `Lists.tsx`, `Events.tsx` |
| Today's filter uses `matchItem` | `web/src/pages/Today.tsx` |
| The words for an add (`addedDone`) | `web/src/lib/copy.ts` |

## Decisions
- **One commit, the ADR-0007 way.** `create_item` with a place builds the item and its sighting record, then calls
  `_write_sightings` with the new document passed in (`new_items`), so the item file is written once, with its
  `last_seen`, next to the sightings line. The subject is `item: add <name> @ <short path>` (kind `catalogue`,
  so it can't be undone from History, like any add; the toast's Undo archives the thing instead).
- **Validation before any write.** The place and time are checked by the same `_sighting_fields` that a sighting
  uses (`home` is `too_vague`, an unknown place is 404, a future time is 422), before an id is chosen.
- **Recent places come from the projection.** `recent_locations` orders by the sighting's `recorded_at` (when it
  was logged, not when it was seen), skips retracted sightings, and the service drops deleted places and `home`.
  It's a query, not a table, so the schema version doesn't change and `rebuild()` covers it for free.
- **A choice is checked, not trusted.** Every id in `choices` must be a live thing (422 `unknown_item`), and a
  choice only replaces the match of the chunk whose text it names, so a stale choice from an old preview can't
  log something unrelated. A list of ids is "+ both": the first is the match, the rest are `also`.
- **`used_today` counts live uses** of the matched thing on today's local day (a wear is a use too).
- **Item search is server-side while you type.** `<ItemPicker>` shows your things (from `/api/items`) filtered
  as you type, and replaces them with `/api/search?limit=8` once it answers for the text in the box, so
  "earbuds" and typos find AirPods Pro.
- **Suggestions are chips and the first group.** The suggested places are both chips under **Where** (one tap,
  visible without opening anything) and the *Suggested* group at the top of the list when it opens.
- **The last currency is a per-viewer convenience** in `localStorage` (wrapped in try/catch); without it, EUR.

## Deviations
- **Tests live in one file.** The draft named `test_catalogue.py`, `test_quick.py` and `test_locations.py`; the scenarios
  share fixtures and read best together, so they are in `backend/tests/test_fast_logging.py`.
- **The subject uses the usual place path.** `item: add Bike lock @ Kitchen / Counter`, with " / " like every
  `seen: … @ …` subject (the draft wrote "Garage › Shelf 2"; the sample home has no garage, so SC-029-01 uses the
  kitchen counter). The diary reads it as "You added Bike lock at the counter, Kitchen".
- **SC-029-03 and SC-029-05 use an empty world.** The sample home's habits already used the watch today and its
  places have long histories, so those two build exactly the sightings and uses the scenario names. SC-029-05 also
  checks that an undone use doesn't count.
- **`choices` take a list too.** "+ both" sends `{"keys": ["house-keys", "car-key-fob"]}`; the first id is the match,
  the rest are the row's `also`, and all of them are logged in one commit. Matches and alternatives carry `category`
  so the dashboard can offer "+ both" only for things of the same kind. A choice moves the fuzzy top match into the
  alternatives, so it can be picked back.
- **`done` covers every intent**, events and the way back included ("Gym: 3 moved", "Back from the gym: 3 things went back").
- **Suggestions don't open the list on focus.** Opening a list the moment a dialog gets focus covered the dialog on a
  phone, so the suggestions are chips under **Where** (visible at once) and the *Suggested* group at the top of the
  list when it opens (a tap, typing or ↓).
- **"Move to…" in a place opens the Log dialog** instead of a picker in every row. The dialog suggests the furniture's
  own spots first (`openLog(…, {places})`), then the likely and recent places; a row stays one line on a phone.
- **The item picker filters on the screen first,** then shows what `/api/search?limit=8` found once it answers for
  the text in the box (so it's instant and still finds "earbuds"). One request serves every picker on Lists.
- **The Add dialog's Undo archives the thing.** An add is a catalogue change, which History can't undo (028), so the
  toast's Undo calls `DELETE /api/items/{id}` (archive), and the message after it says "Archived Bike lock".
- **Add with a place stays where you are.** Find already answers for it; without a place the dialog still opens the
  thing's page, where "Log where it is…" is the primary action.
- **The category line follows the server's rule**: it shows the guess only when the server would use it (score ≥ 0.5
  and not Other); otherwise it says "Pick a category, or leave it for Organise." and shows the picker with the likely
  categories as chips.
- **"Track uses"** shows the (empty) calendar, which explains itself; a use logged with **Used it today** keeps it on.
- **Category chips from 860 px down**, not only below 560 px: between the two the tree was a 12rem scroll box above the
  list (the finding the slice addresses). Rows become cards below 560 px as planned.
- **Items sorts by name too**, both ways, and the sort, the text and "Show archived" are in the address with the
  category and place. A filter with no match offers "Add “x”".
- **Two more automated web scenarios** (SC-029-10 `lib/quicklog.ts`, SC-029-11 `lib/suggest.ts`) and two manual ones
  (SC-029-12 the Add dialog, SC-029-13 Items on a phone). `addedDone` is tested next to the 028 copy.
- **`garment` on search results**, so the shared actions say "Wore it today" for clothes on Find too.
- **The quick log's "Add “x”"** drops a leading "the/my/a" from the name it fills in ("the flux capacitor" → "Flux capacitor").
- **`PlaceSelect`'s `emptyLabel` is now `placeholder`** (the plan's name); the Items filter says "All places".
- **The check dialog's "Somewhere else"** is a `PlacePicker` too, so it suggests recent places.

- **Fixed in review.**
  - The Log dialog's "Or type it" line saves only a sighting. Before, Enter applied whatever the quick log
    understood, so "used watch" typed there logged a use. Now any other reading says
    "This line logs where things are…".
  - **← Back** shows only when the history entry before this one is a lastseen page. The order of entries
    is stamped in `history.state`. Counting hash changes wasn't enough: open a link to a thing, go to Items,
    then press browser Back, and **Back** would have left the app.
  - Pressing Save or Cancel in an inline edit keeps the cursor in the field (mousedown is prevented).
    Safari doesn't focus a pressed button, so the field's blur used to save before Cancel ran.
  - An archived thing's page shows no actions. Seen it here, Moved it… and Used it today answer 404 for an
    archived thing, so the page now says to bring it back first.
  - Lists shares its one `/api/items` request even while it loads. Before, every picker fetched for itself
    until the request came back. A failed request now shows its error with Try again.
  - The diary reads `item: add X @ place` only when the commit touched a place, and it splits at the last
    " @ ". So "Cable @ desk" without a place stays a name.
