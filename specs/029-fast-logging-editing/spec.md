# 029: Log a thing in three taps, and fix it where you see it

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T10)   **Date:** 2026-10-02
**Depends on:** 001 (items), 003 (sightings), 016 (quick log), 027 (Combobox, Chip, toasts), 028 (undo, copy)

## Why
Logging is the thing you do most, and it was the slowest part of lastseen:
- **Log a sighting** meant scrolling two long lists (34 things, 38 places) with nothing suggested: not the
  places the thing usually is, not the places you used a minute ago.
- Adding a thing took 7 taps and 2 changes before Find could answer for it: add it, open it, then
  "Log where it is…". The category it was filed under appeared only after saving, often as "Other".
- In the quick log, "keys in the key bowl" showed "House keys · or Car key fob", but you couldn't pick the
  fob. Enter did nothing until the preview arrived. Logging "used watch" twice went through with no
  warning, and the message said "Logged: Log a use today: …".
- On a thing's page you couldn't fix a typo in its name, or set its brand, model, colour, notes or photo.
  "Seen it here" was only on Find. A key ring showed an empty "Used" calendar.
- On a phone the Items table was cut off, the category list was a scroll box above the list, and the
  filters reset every time you opened a thing and came back.

## What you get
**Places you'd pick, first.** Every place picker is a type-to-filter list. When it opens, its first group
is *Suggested*: the thing's three likeliest places, then the places you logged something at most recently.
In **Log where something is** the same suggestions are one-tap chips under **Where**, so on a phone:
tap **Log**, type "keys", tap *Key bowl of the entry table, Hall*, tap **Save**. The message reads
"House keys → Key bowl of the entry table, Hall" with **Undo**.

**Or just type it.** The dialog's first line is "or type it: glasses on the sofa". lastseen reads it as you
type and fills in **What** and **Where**; Enter saves it.

**Add a thing that's already somewhere.** **Add an item** has **Where is it now?**. With a place, the thing
and its first sighting are one change (`item: add Bike lock @ Garage / Shelf 2`), so Find answers for it
straight away. Under **Name** you see what lastseen will file it under ("Category: Tools · suggested ·
Change"); when it can't tell, it says "Pick a category" instead of guessing "Other". **Save & add another**
keeps the dialog open for the next thing, with the same place. The price has a currency, and the last one
you used is the default. **Add “x”** on a search with no answer, and on a word the quick log didn't know,
opens the dialog with the name filled in.

**A quick log that lets you choose.** Each "or Car key fob" is a button that swaps the match; **+ both**
logs both when they're the same kind of thing. A thing you already used today says "already logged today
×1", and Enter asks once more before it logs it again. While you type, the old preview fades until the new
one arrives, and Enter always sends what's typed: if lastseen didn't understand it, the reasons appear
under the line. The message says what happened, in the past tense: "Used today: Steve Madden watch,
AirPods Pro". The quick log is on Find too ("Or log something").

**Fix a thing where you see it.** On a thing's page the name, and the brand · model · colour line, have a
pencil: Enter saves, Esc cancels, and "Saved" shows for two seconds. Notes and a photo are in Details.
The actions are the same as on Find: **Seen it here** (or **Log where it is…**), **Moved it…**,
**Used it today**, **Checked — not there**. A thing you've never used, outside the wardrobe, shows
"Track uses" instead of an empty calendar. **← Back** goes back to where you came from (Find, a place, a
list); opened from a link, it's **← Items**.

**Items on a phone.** Under 560 px each thing is a card (name, critical, where, how long ago) and the
categories are a row of chips. The list says "12 of 34", can be sorted by name or by last seen, can show
archived things (with **Restore**), and each row has **Moved it…**. The category, place, text, sort and
"show archived" are in the address, so Back returns to the same list. The text filter matches the name,
brand, model, tags, other names, category and place, on Items and on Today alike.

## API
| Call | What |
|---|---|
| `POST /api/items` | also takes `location` and `seen_at`. With a location: one commit `item: add <name> @ <place>` writes the item file (its `last_seen` set) and the sighting; 422 `too_vague` for `home`, 404 for an unknown place, and nothing is written |
| `GET /api/locations/recent?limit=6` | `[{id, phrase, path, kind, at}]`: distinct places of live (not undone) sightings, newest first, without deleted places and `home`. `limit` is 1–20 |
| `POST /api/quick` | also takes `choices: {text: item id \| [item ids]}`, which replaces the match for that chunk (422 `unknown_item` for an id that isn't a live thing). Rows of a use or a wear have `used_today`; matches and alternatives have `category`; a row picked as several has `also`. The response has `done`, the past-tense message |
| `GET /api/search` | each result's `item` also has `garment` |

## Scenarios

### SC-029-01 Create an item already placed, in one commit
Given the sample home
When  `POST /api/items {name: "Bike lock", location: "kitchen-counter"}`
Then  HEAD advances by exactly one commit, `item: add Bike lock @ Kitchen / Counter`, of kind `catalogue`
And   that commit adds `items/bike-lock.yaml` with `last_seen` at the Counter and one sightings line
And   `GET /api/items/bike-lock` reports that place, Find answers "bike lock" with it, the diary says
      "You added Bike lock at the counter, Kitchen", and `World.rebuild()` reproduces `Store.snapshot()`

### SC-029-02 Create with a vague place writes nothing
Given `POST /api/items {name: "Bike lock", location: "home"}` (and, separately, `location: "nowhere"`)
Then  the answer is 422 `too_vague` (404 `not_found`), HEAD is unchanged and there's no `items/bike-lock.yaml`

### SC-029-03 Recent places
Given sightings at the shed, the hall, the kitchen counter, the hall and the desk (in that order), the desk
      sighting undone, and the shed deleted
When  `GET /api/locations/recent?limit=6`
Then  the result is `[hall, kitchen counter]`: newest first, no duplicates, nothing only an undone sighting
      named, and no deleted place

### SC-029-04 Quick-log choices override the fuzzy match
Given "keys in the key bowl" matching House keys with Car key fob as an alternative
When  `POST /api/quick {text, apply: true, choices: {"keys": "car-key-fob"}}`
Then  the sighting is for Car key fob, and `done` is "Car key fob → Key bowl of the entry table, Hall"
And   `choices: {"keys": ["house-keys", "car-key-fob"]}` logs both in one commit
And   `choices: {"keys": "nope"}` is 422 `unknown_item` and writes nothing

### SC-029-05 Repeat use is flagged in the preview
Given "used watch" already applied today
When  `POST /api/quick {text: "used watch"}`
Then  the row for Steve Madden watch has `used_today == 1`, and nothing is written

### SC-029-06 Past-tense done string
Given `POST /api/quick {text: "used watch and airpods", apply: true}`
Then  `done` is "Used today: Steve Madden watch, AirPods Pro"
And   "keys in the key bowl" says "House keys → Key bowl of the entry table, Hall", "washed jeans" says
      "Washed Blue jeans", and "going to the gym" says "Gym: 2 moved" (or what the routine moved)

### SC-029-07 Shared item matcher
Given `matchItem` in `format.ts`
When  the query is "drawer 1", "chargers", "apple" (a brand) or "ear" (another name)
Then  things that match by place, category, brand and other name are all found, and a query that matches
      nothing finds nothing (vitest)

### SC-029-08 Log a sighting in three taps on a phone (manual)
Given 375 px and the **Log** tab button
When  an item is typed and one of the suggested place chips is tapped
Then  **Save** writes the sighting and the message reads "House keys → Key bowl of the entry table, Hall · Undo"

### SC-029-09 Rename an item inline (manual)
Given the page of "Umbrela"
When  the pencil is pressed, the name is changed to "Umbrella" and Enter is pressed
Then  the heading updates, "Saved" shows, a message with Undo appears and History shows the edit

### SC-029-10 Quick-log choices and the second Enter
Given a preview (`web/src/lib/quicklog.ts`)
When  an alternative is picked, **+ both** is offered, the text changes, or a row was already used today
Then  `choices` maps the chunk to the picked id (or both ids), **+ both** is offered only when the match and
      the alternative share a category, the preview is stale once the text differs from what it parsed,
      and a repeat use needs a second Enter (vitest)

### SC-029-11 Suggested places for a picker
Given the thing's likely places, places from the screen (a piece of furniture's spots) and recent places
When  the suggestions are put together (`web/src/lib/suggest.ts`)
Then  there are at most 6, the screen's places come first, then the likeliest three with their chance, then
      recent places; none repeats, the thing's current place is left out when moving it, and `home` never
      appears (vitest)

### SC-029-12 Add an item with a place, a currency and "add another" (manual)
Given **Add an item** at 375 px
When  a name is typed, the suggested category shows under it, a place is picked under **Where is it now?**
      and **Save & add another** is pressed
Then  the message says "Added Bike lock → Counter, Kitchen" with Undo, the dialog stays open with the cursor
      in **Name** and the place kept, and the next thing gets the same currency

### SC-029-13 Items on a phone (manual)
Given Items at 375 px in light and dark themes
When  a category chip, a place, a filter word and "Last seen" sort are chosen, a thing is opened and Back is pressed
Then  the rows are cards with no sideways scroll, the same filters and sort are still applied, and the count
      reads "{shown} of {total}"
