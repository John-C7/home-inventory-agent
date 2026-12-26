# 043: Drag things on the plan, and see where they get lost

**Repo:** lastseen   **Status:** in progress   **Date:** 2026-12-26
**Depends on:** 031 (zoom, hit areas), 033 (search records), 041 (the plan bar), 028 (Undo)

## Why
The plan shows that three things are on the desk, not which, and moving one meant opening a panel and a picker. And after a
few months of Lost mode the diary knows exactly where the keys keep turning up, but nobody can see it.

## What you get
**Move things.** On the Map, **Move things** shows what's on each piece of furniture. Tap the Desk and its things fan out
beside it as labels; drag one onto the Sofa and it's moved: one ordinary sighting, with Undo. The place under your finger is
outlined and named as you go. Rest on furniture with shelves or drawers for a moment and they open as a list to drop on.
Zoomed in, holding a thing near the edge scrolls the plan. The away places under the plan (Bag, Car) take a drop too.
Dropping back where it was, or on nothing, changes nothing. No dragging needed: tap or press Enter on a label and pick the
place from a list.

**Where things get lost.** The **Lost and found** layer colours the plan by your finished searches. **Turned up here** counts
the searches that ended with a find in that place; **Looked, not there** counts the times you looked in vain. Four steps
(1, 2–3, 4–6, 7 or more), each box also carries its number, so colour is never the only sign. Pick the last 30 days, 90 days, a year or
everything. Below the plan the same thing in words, busiest first: "Key bowl, Entry table: 4 times (House keys 3, Wallet)".
It says so when there are fewer than five searches to go on.

## API
| Call | What |
|---|---|
| `GET /api/plan` | every place also has `things: [{id, name}]`, by name (`items` keeps the names) |
| `GET /api/plan/lost?days=90` | `{days, searches, found, gave_up, enough, places: [{id, name, kind, phrase, room, found, missed, items: [{id, name, found, missed}]}], unplaced}`. `days` is 1–3650, or left out for everything. Only live, finished searches count (an undone one doesn't). A place that was deleted since isn't listed; `unplaced` says how many stops that leaves out. Read only |
| `POST /api/sightings` | unchanged: a drop is `{item, location, source: "placed"}`, the same commit as Log's "Where is it now?" |

## Scenarios

### SC-043-01 The plan says which things are where
Then  each place's `things` has the ids and names of what was last seen exactly there, matching `items`

### SC-043-02 A drop is an ordinary, undoable move
Given a thing on the Desk
When  it's dropped on the Sofa
Then  one `placed: …` commit is written, the plan shows it there, and undoing the commit puts it back

### SC-043-03 The layer counts finds and misses per place
Given a search that looked in two places in vain and found the thing in a third, and one that was given up
Then  the find counts once for its place, every "not here" counts as a miss for its place, and each names the thing

### SC-043-04 Undone searches don't count
Given a finished search whose find was undone
Then  neither its find nor its misses are counted

### SC-043-05 Only the days you asked for
Given searches from last week and from last year
When  the layer is asked for 30 days
Then  only last week's count; `days` of 0 or "soon" is 422

### SC-043-06 A place that's gone is left out, and said
Given a search that stopped at a place deleted since
Then  the place isn't listed, `unplaced` counts the stop, and the rest is unchanged

### SC-043-07 The drop goes where the finger is
Given furniture smaller than a fingertip, furniture inside a room, and an open list of shelves
Then  the shelf wins over furniture, furniture over its room, the nearest of two hit areas wins, and outside everything is no place

### SC-043-08 Furniture counts what's on it
Given finds on two shelves of a desk and one on the desk itself
Then  the desk shows 3, and the steps are 1, 2–3, 4–6, 7 or more

### SC-043-09 Drag a thing and read the layer in the browser, on a desktop and a phone (manual)
Covered by Playwright in `web/e2e/move.spec.ts`.
