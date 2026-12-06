# 014: Floor plan (2D) and the house in 3D

**Repo:** lastseen   **Status:** done (iteration 2). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 002 (locations), 005 (locator), 006 (dashboard)   **Used by:** 015 (photo map), 012 (splat viewer, later)

## Why
"Top shelf of the desk, Room 1" is a good answer. Seeing the desk glow on a plan of your home, with the rest of the house dimmed, is faster to act on. A drawn plan is also the frame that photos are placed in (015), so it has to exist before any 3D reconstruction.

This spec replaces the "2D floor plan" section of 012 for iteration 2. It uses axis-aligned boxes rather than polygons: easy to draw, and good enough for rooms and furniture. Polygons and rotation are later.

## Geometry
- An optional `geometry` block on `room`, `zone` and `spot` records in `locations.yaml`: `{x, y, w, d, h, z}`, in metres, in one **home frame**.
  - `x` points right and `y` points down the page, as drawn. `z` is up from the floor.
  - `x, y` is the box's top-left floor corner, `w` its width along x, `d` its depth along y, `h` its height, and `z` the height of its bottom (a wall cabinet has `z > 0`).
- Defaults: `h` is 2.5 m for rooms, 0.8 m for zones and 0.12 m for spots; `z` is 0.
- Bounds: `w` and `d` are 0.05–100 m, `h` 0.02–10 m, `z` 0–10 m. All values are rounded to 1 mm.
- Virtual places (Bag, Car…) have no geometry. They're shown in an "Away from home" strip.
- The key is absent while a place is undrawn, so existing YAML is unchanged until someone draws.

### Validation (whole plan, after applying every change in the request)
- A zone must lie inside its room, with 5 cm tolerance.
- A zone can't be drawn before its room (`parent_not_on_plan`).
- A spot with geometry must lie inside its zone horizontally, at a height between the zone's bottom and 30 cm above its top.

### Proposed layout
Anything undrawn gets a **proposed** box, flagged `proposed: true` and never saved unless asked:
- **Rooms:** 3.6–6 m × 3.2 m, laid out left to right after the drawn rooms, wrapping at 13 m.
- **Zones:** a grid inside the room, each box pushed against its cell's wall.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/plan?item=<id>` | – | 200 `{rooms:[{id,name,kind,phrase,geometry,proposed,heat,items,zones:[…spots:[…]],shots,map}], away, bounds, item, unsaved}` | 404 unknown item |
| PUT | `/api/plan` | `{"places": {"<id>": {x,y,w,d,h?,z?} \| null}}` | 200 `{changed, commit}`: **one commit** `plan: Room 1, Desk, Nightstand` (then "+N more") | 404, 422 `validation_error` / `not_on_plan` / `outside_parent` / `parent_not_on_plan` (with `place`) |

About the fields in the GET response:
- `heat`: the locator's p (005) for the item, summed up the tree, so a zone's heat includes its spots and a room's includes its zones.
- `items`: the names of items whose last-seen place is exactly this node.
- `map` (015): whether a photo map exists for the room, and the box it was built in.

## Dashboard (`#/map`)
- **Floor plan tab:** an SVG where one unit is one metre, over a 50 cm grid.
  - Room names sit above the room, or inside along the bottom wall when another room is directly above.
  - Zone names go inside, or below thin boxes.
  - With an item picked ("Where's…"), zones are shaded by heat and the search-order top gets an outline. Otherwise each zone shows a count badge.
  - Edit mode: drag to move (a room carries its zones), drag the corner square to resize, 5 cm snap. "Save" is one PUT. "Keep suggested layout" saves every proposed box.
- **3D tab:** a three.js dollhouse built from the same data.
  - Floors, walls cut at 1 m, and zone boxes at their real height and elevation.
  - Heat tints and glows zones, and labels are CSS2D.
  - OrbitControls. Point clouds from 015 are loaded per room.
  - The three.js chunk (~560 kB) loads only when the tab opens.

## Scenarios

### SC-014-01 Undrawn places get a proposed layout
Given a home with rooms and zones and no geometry
When  I GET /api/plan
Then  every room and zone has a proposed box, flagged `proposed: true`
And   rooms don't overlap, zones sit inside their room, and `unsaved` counts the proposed boxes
And   virtual places are listed under `away`, and the sample home is fully drawn (`unsaved: 0`)

### SC-014-02 Saving a layout is one commit
When  I PUT geometry for Room 1, Desk and Nightstand
Then  exactly one commit "plan: Room 1, Desk, Nightstand" writes their `geometry` blocks, with defaults filled in
And   re-sending unchanged geometry makes no commit (`changed: 0`)

### SC-014-03 Zones must fit inside their room
When  a zone's box extends more than 5 cm outside its room
Then  422 `outside_parent` names the place, and HEAD doesn't move

### SC-014-04 Draw the room before the places inside it
When  I give a zone geometry while its room has none
Then  422 `parent_not_on_plan`. Sending both in one request succeeds

### SC-014-05 Geometry is validated
When  a width is negative, a value isn't a number, a required key is missing, a height is over 10 m, or a virtual place gets geometry
Then  422 (`validation_error`, or `not_on_plan` for virtual places)

### SC-014-06 The heat map follows the locator
Given the sample home and the Steve Madden watch
When  I GET /api/plan?item=steve-madden-watch
Then  the Desk zone's heat equals the sum of the item's p over the Desk and its spots
And   a room's heat ≥ its zones' heat, and rooms plus away places sum to ≈ 1

### SC-014-07 Places list the items last seen there
Then  Hall › Entry table › Key bowl lists "House keys"

### SC-014-08 Clearing geometry, and rebuild equivalence
When  I PUT `{"<desk>": null}`
Then  the `geometry` key disappears from locations.yaml
And   `World.rebuild()` reproduces `Store.snapshot()` exactly

### SC-014-09 Renaming keeps the geometry
When  I rename Room 1 to Bedroom
Then  its geometry is unchanged

### SC-014-10 Editing the plan in the browser (manual)
In edit mode, dragging a zone moves it in 5 cm steps, and the corner square resizes it. "Save 2" makes one commit and shows a toast. "Discard" restores the saved plan.

### SC-014-11 The answer on the plan (manual)
With "Steve Madden watch" selected, the Desk glows and is outlined as "check first", the room label shows 94%, and the "Away from home" chips show their share.

### SC-014-12 3D view (manual) (retired by 048)
The 3D tab shows every room with walls cut at 1 m and the zones at their height. With an item selected, the top place has an amber label ("Top shelf · Desk 87%"). Orbiting and zooming work. The three.js chunk isn't loaded until the tab opens. No console errors.

### SC-014-13 Phone width (manual)
At 375 px, the plan scales to the width with no horizontal page scroll, and the toolbar wraps.

## Non-goals
- Rotated boxes, polygons, doors and windows (012 / RoomPlan import).
- Snapping zones to walls, collision between zones, multi-floor homes.
- Drawing spots in the editor. Spot geometry is accepted by the API, and the UI derives spots from zones.

## Open questions
- Should a room carry a floor number, for houses with stairs?
