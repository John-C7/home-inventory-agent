# 016: Usage tracker and quick log ("used watch and airpods")

**Repo:** lastseen   **Status:** done (iteration 2). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 001 (items), 003 (git world repo), 004 (search scorer)   **Used by:** 017 (wardrobe: wearing is a use)

## Why
Knowing *what you use* answers different questions from *where it is*:
- What do I reach for every day?
- What haven't I touched in two months?
- What does my €349 headphone cost per use?

It also sharpens "where is it": something used this week is clearly still around, so it shouldn't nag as "not seen for 14 days".

## Inputs
- **Tap:** the Today page shows the things you usually use by now first (a habit score from the last 28 days, with the same weekday counted double), then everything else. One tap is one use.
- **Typed:** one line, previewed before anything is written:
  - `used watch and airpods` → 2 uses
  - `wore office blue` → the saved outfit (017)
  - `wore grey hoodie, black chinos` → 2 wears
  - `house keys in the key bowl` / `put the passport in my bag` / `left sunglasses in the car` → a sighting (003)
  - `washed jeans and white tee` → laundry (017)
- **Parsing:**
  - A leading verb sets the intent (`used/use/took/charged`, `wore/wearing`, `washed`, `put/left/placed/moved/found/saw/packed`). With no verb, it's a sighting if a place is named, else a use.
  - The place is split off at the last preposition (`in/on/at/into/under/by/near/→`) whose right-hand side names a real place.
  - Place matching scores how much of the query a place's words cover (the place's own name and its ancestors', stemmed, fuzzy ≥ 85), then how much of the place's words the query covers. So `desk` → the Desk zone, but `desk top shelf` → its spot.
  - The item text is split on `, ; + & and plus`. Each chunk is scored with the search scorer (004), accepted at ≥ 0.5, and near ties are listed as alternatives.

## Storage
- `uses/YYYY/MM/DD.jsonl` in the world repo, by local day of `used_at`:
  ```json
  {"id":"u_20261001T074500_a1b2c3","item":"steve-madden-watch","used_at":"…","recorded_at":"…","source":"click","outfit":null,"note":""}
  ```
- `source` is one of `click`, `typed`, `worn`, `outfit`. One commit per action: `used: Steve Madden watch, AirPods Pro` (then "+N more").
- **Undo never rewrites history.** It appends `{"id":"x_…","retracts":"u_…","recorded_at":"…"}` to the original use's day file, with the commit `undo use: <name>`. The projection's `uses.retracted` flag nets it out.
- Record ids use 3 random bytes. Same-second collisions in a 10-item bulk write are negligible.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| POST | `/api/uses` | `{items[], used_at?, source?, note?}` | 201 `{count, uses, commit}` | 404 unknown item, 422 empty / > 50 / future / bad source |
| DELETE | `/api/uses/{id}` | – | 200 `{retracted, commit}` | 404, 409 `already_undone` |
| GET | `/api/today?date=` | – | `{date, used:[{item, count, uses}], suggestions:[item + habit], outfits, total}` | |
| GET | `/api/usage?period=day\|week\|month\|7d\|30d&date=&category=` | – | `{from, to, days, per_day, total, active_days, items:[{item, per_day, count, days_used, last_used}], by_category, idle, idle_days}` | 422 bad period |
| GET | `/api/items/{id}/usage?days=91` | – | `{total, days_used, per_week, last_used, streak, calendar:[{date,count}], cost_per_use, currency, recent}` | 404 |
| POST | `/api/quick` | `{text, apply?: false}` | 200 parsed: `{intent, items:[{text, match, alternatives}], item_ids, outfit, place, summary, problems, ready, applied, commit?}` | 422 `not_understood` on apply when not ready |

- **Windows:** a week runs Monday to Sunday, a month is the calendar month (leap years included), and `7d`/`30d` are the rolling days ending on `date`.
- **Streak:** consecutive days with a use, ending today (or yesterday, if today has none yet).
- **Cost per use:** `purchase.price / total uses`, in the purchase currency, never converted.

## Interplay with the rest
- **Staleness (006):** an item isn't "not seen for 14+ days" if it was *used* within 14 days. A use is evidence you still have it.
- **Organise:** a new queue, "Not used for 60+ days", for things you track usage of (used at least once, or any garment). Actions: "Used it today" and "Archive".

## Scenarios

### SC-016-01 Logging uses is one commit
When  I log the watch, the AirPods and the watch again
Then  2 uses are recorded in one commit "used: Steve Madden watch, AirPods Pro", appended to today's uses file with source `click`
And   the HTTP round trip works: POST 201, usage total ≥ 1, DELETE 200, a second DELETE 409 `already_undone`

### SC-016-02 Undo appends a retraction
When  I undo a use
Then  the original line stays, and a `retracts` line is appended in commit "undo use: Steve Madden watch"
And   today no longer counts it, and undoing again is 409

### SC-016-03 Validation
Then  an empty list or a bad source is 422, an unknown item is 404, a future `used_at` is 422, and HEAD doesn't move

### SC-016-04 Today groups uses and suggests habits
Given the watch used twice today, AirPods on the same weekday 1 and 2 weeks ago, a charger on two other days, and glasses yesterday
Then  "used" is [(Watch, 2)], and the suggestions are AirPods (habit 4), Charger, Glasses

### SC-016-05 Windows and aligned days
Then  the week of Thu 1 Oct 2026 is 28 Sep – 4 Oct, Feb 2028 has 29 days, and 30d ends on the anchor
And   a 7d report's per_day, items and totals line up with its days

### SC-016-06 Idle items
Then  items unused for 30+ days, including never-used ones, are listed never-used first, then by oldest use

### SC-016-07 Item usage: calendar, streak, cost
Given a €120 watch used today, yesterday, 2 days ago and 5 days ago
Then  the streak is 3, there are 4 uses on 4 days, and the cost per use is €30

### SC-016-08 Quick log: preview, then apply
When  I send "used watch and airpods"
Then  the preview says intent `used` with [steve-madden-watch, airpods-pro] and writes nothing
And   apply = true makes one commit, with source `typed`

### SC-016-09 Quick log: places
Then  "house keys in the key bowl", "put the passport in my bag", "charger on the desk top shelf" and "left sunglasses in the car" resolve to the right place (and item)
And   applying one records a sighting there

### SC-016-10 Quick log refuses what it didn't understand
When  I send "used the flux capacitor"
Then  `ready: false`, and the problems name "flux capacitor". Applying is 422 `not_understood`, with no commit

### SC-016-11 Quick log: wore and washed
Then  "wore office blue" resolves to the outfit, and "washed jeans and white tee" to 2 garments. Applying the outfit shows it under today's outfits

### SC-016-12 Rebuild keeps uses and retractions
Then  `World.rebuild()` reproduces the snapshot, including retracted flags, and today's view is unchanged

### SC-016-13 A recent use means it isn't stale
Given the watch last seen 20 days ago
Then  it's stale. After a use 2 days ago, it isn't, in both Organise and the summary

### SC-016-14 The unused queue
Then  a never-worn garment and an item last used 90 days ago are listed, and a never-used passport isn't

### SC-016-15 Today page (manual)
Tapping a tile adds it to "Used today", with ×2 on a second tap, and × undoes the last one. Typing shows a live preview with green or red chips and the place, and Enter logs it. Last 7 / 30 days show per-day bars, an item × day grid, categories and idle items. It works at 375 px.

## Non-goals
- Automatic use detection (NFC tags, phone sensors). Using a thing doesn't move it: no sighting is inferred.
- Duration of use, and multiple people. Per-person use comes with 013's household members.
