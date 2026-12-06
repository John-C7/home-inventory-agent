# 023: Click a place on the map and see it

**Repo:** lastseen   **Status:** done (iteration 4). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 002 (places), 005 (locator), 014 (plan), 015/022 (photos and cameras), 020 (commit index)

## Why
You look at the plan and wonder what's on the desk. Clicking it should open the desk:
- what's on each shelf and in each drawer;
- what's probably there;
- a photo of it;
- what changed there lately;
- a way to confirm, rule out or move things on the spot.

## What you get
`GET /api/places/{id}/view` returns, for a room, a piece of furniture (zone) or a spot:

| Field | What |
|---|---|
| `children` | Spots (or a room's zones), **top to bottom**: by geometry when drawn, else by name ("Top shelf", "Hanging rail", "Desk top", "Drawer 1", "Drawer 2", "Bottom"). Each lists the items last seen there, newest first |
| `items` | Items last seen on the place itself |
| `probably` | Items last seen elsewhere that the locator still gives at least 15% here |
| `photos` | Room photos (015) that look at it, each with the place's box projected into the photo as a 0–1 polygon, how much of it is in frame, and the distance. A room lists all its photos |
| `topdown` | The room's bird's-eye map, for a top-down crop when no photo shows it |
| `recent` | The last 8 commits that moved things in or out of it or its spots (commit index, 020). `/api/commits?place=` now includes everything inside the place too |

## UI
- **Plan:** click a room or a piece of furniture to open a side panel (Esc or × closes it).
- **3D:** click a box to open the same panel; the camera frames that piece of furniture.
- **Elsewhere:** `#/place/<id>` shows it as a page, and the Places page and answer cards ("Top shelf of the desk") link to it.
- **The panel:**
  - The photo, with the place outlined in amber.
  - A front view: one band per spot, holding its items.
  - Rows with **Still here** (a sighting), **Not here** (a check: the guess moves elsewhere) and **Move to…**.
  - **Found it here** for the "probably" items.
  - **Put something here.**
  - Recent changes, linking to History.

## Scenarios

### SC-023-01 The desk shows its spots top to bottom with their items
Then  the Desk's view lists Top shelf, Desk top, Drawer 1 in that order, with exactly the items last seen there, and its path is Room 1 › Desk
And   names order Top shelf, Hanging rail, Desk top, Drawer 1, Drawer 2, Bottom; geometry beats names

### SC-023-02 Probably here
Then  each "probably" item has at least 15% here, was last seen elsewhere, and they're sorted by probability

### SC-023-03 Photos that show it carry its outline (retired by 048)
Then  the synthetic room's photo shows the Desk (the table) fully in frame, low and mid-image, 1.82 m away; a room lists its photos without outlines

### SC-023-04 Recent changes include its spots
Then  every recent commit touched the place or one of its spots, and `commits(place=…)` filters the same way

### SC-023-05 API
Then  the Sofa's view names its room; an unknown place is 404, "home" is 422 `too_vague`, and a room's children are its zones

### SC-023-06 Place panel (manual)
Click the TV unit on the plan to get its panel, with the room photo and the unit outlined. Click a box in 3D to get the same panel, with the camera framing it. Still here / Not here / Move to… each make one commit and refresh the panel. It works at 375 px, where the panel sits below the plan.
