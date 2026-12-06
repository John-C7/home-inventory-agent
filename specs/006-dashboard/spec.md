# 006: Dashboard (React)

**Repo:** lastseen   **Status:** done (iteration 1). Scenarios tagged *(manual)* were checked by hand; iteration 2 automates them with Playwright   **Date:** 2026-09-30

## Why
The whole product meets you in one screen: a search box that answers "where's my…?", plus an organiser view that keeps the catalogue tidy (things never placed, not seen in a while, uncategorised, duplicates).

## Stack
React 19 + TypeScript + Vite. No UI kit. CSS custom properties for light and dark themes. Fonts bundled via `@fontsource` (IBM Plex Sans, IBM Plex Mono), so it works offline. Dev server on :5173 proxies `/api` to the backend on :8000. `npm run build` output is served by the backend at `/`.

## Pages (hash routes)
| Route | Page | Contents |
|---|---|---|
| `#/` | **Find** | Big search box ("Where's my…"), example chips, answer cards. Below: tiles (tracked, seen in 24 h, stale > 14 d, never placed), a "Recently moved" feed from git history, and "Needs attention" |
| `#/items` | **Items** | Category tree filter (with counts), location filter, text filter, table (name, brand, category, location phrase, last seen), multi-select → bulk move, "Add item" with a live category suggestion |
| `#/places` | **Places** | Room cards laid out as nested blocks (room → zones → spots) with item counts and the items at each place. Add room/zone/spot, rename |
| `#/categories` | **Categories** | Taxonomy tree with counts, keywords, stickiness and recall. Add subcategory, edit behaviour |
| `#/organise` | **Organise** | Four queues with one-click fixes: never placed → log a sighting; stale (critical first) → "seen it" or "check"; uncategorised (`other`) → pick a suggestion; possible duplicates → archive one |
| `#/item/<id>` | **Item** | Header with category path and photo; the answer line; likely-now bars with search order; actions (seen here, moved…, checked, not there); **version timeline** (commit short sha, blob sha, date, change badge, phrase, diff toggle); sightings list |
| `#/history` | **History** | World repo commit feed (message, time, files) with a diff viewer |

## Answer card (the product's core)
```
Steve Madden watch                          Accessories › Watches
LOCATION   Top shelf of the desk, Room 1
LAST SEEN  Thu 1 Oct 2026, 21:40 · 17 h ago · manual
VERSION    commit a1b2c3d · blob 9f8e7d6                     [History →]
BEFORE     Cabinet, Bathroom (29 Sep) ← Nightstand, Room 1 (26 Sep)
LIKELY NOW ████████████ Top shelf 81%  ██ In your bag 9%  █ Elsewhere 4%
[Seen it here]  [Moved it…]  [Checked — not there]
```

## Scenarios

### SC-006-01 Search answers as you type (manual)
When  I type `steve madden watch` on Find
Then  within 300 ms (150 ms debounce) an answer card shows the location phrase, last seen, and version
And   pressing Enter opens the first result's item page

### SC-006-02 Keyboard first (manual)
When  I press `/` anywhere
Then  the search box gets focus. `Esc` clears it

### SC-006-03 Tiles summarise the home
Then  Find shows counts for tracked items, seen in the last 24 h, stale (not seen for 14+ days) and never placed, matching `/api/summary`

### SC-006-04 The version timeline is the git history (manual)
When  I open the watch's item page
Then  I see one row per version with the short commit, short blob, time, change badge and place
And   "diff" shows the unified diff from `/api/versions/{commit}/diff`

### SC-006-05 Log a sighting with an optional photo (manual)
When  I choose "Seen it here…", pick a place from the tree, optionally attach a photo, and save
Then  the card updates to the new place and the timeline shows a new version

### SC-006-06 Bulk organise (manual)
When  I select 3 items on Items and move them to "In your bag"
Then  one commit is created (003 SC-003-06) and the table updates

### SC-006-07 Organise queues fix things in one click
Given an item in `other`
When  I open Organise
Then  it's listed under "Uncategorised" with the top suggestion as a button that applies it

### SC-006-08 Empty home
Given a fresh install with no items
Then  Find shows an empty state with "Load sample home" (POST `/api/admin/seed`) and "Add your first item"

### SC-006-09 Themes and small screens (manual)
Then  the page follows the system light/dark theme, and at 375 px wide nothing scrolls sideways

## Non-goals
- Floor plan drawing and 3D view (spec 012).
- Auth (spec 013). Iteration 1 is single-user on localhost.
- Frontend unit tests in iteration 1 (type-check + build only). Add Vitest + Testing Library in iteration 2.
