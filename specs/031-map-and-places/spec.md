# 031: The map and your places work on a phone

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* still need a check by hand (T9)   **Date:** 2026-10-02
**Depends on:** 002 (places), 014 (plan), 019/022 (3D, photo maps), 023 (place view), 027 (components, sheets, tokens),
028 (Undo), 029 (place pickers), 040 (B-02 the list lock, B-03 typed edits, B-09 deleting places, B-17–B-20 plan fixes)

## Why
You stand in the bedroom with a phone and want to say "everything on the wardrobe is still there", or move the desk
to the study. Iteration 4 made that hard:
- On a 390 px phone the floor plan was 319 × 166 px for the whole home. Resize handles were 4 px, furniture labels
  6 px, and the plan turned off pinch zoom without offering its own, so nothing could be tapped reliably.
- Tapping the Desk opened its panel *below* the plan and the "Away" strip, off-screen, with no sign anything had
  happened. Its × scrolled away with the panel.
- The panel listed every thing twice (chips in the front view, then the same rows again), each row with three
  buttons on three lines; the Wardrobe's panel was 36 buttons long. "Move to…" only offered the Wardrobe's own
  shelves and Away.
- Confirming that the wardrobe still holds what it held took one tap per thing.
- A place could only be renamed with a pencil and a prompt, never moved to another room, and deleting one wasn't
  possible from the app at all, though the API could.
- The layout editor only resized from the bottom-right corner, had no numbers, no undo, no delete and no keyboard.
- Every write (even "Still here" in the 3D drawer) rebuilt the 3D scene: the camera jumped back, point clouds
  flashed, and the whole-home view cropped rooms on a portrait screen. Labels for every piece of furniture piled up.

## What you get
**A plan you can zoom.** Pinch, or Ctrl/⌘ + scroll, zooms the floor plan; one finger (or the mouse) drags it once
it's zoomed in. **+**, **−** and **⤢ Fit** sit in the plan's corner (44 px). Tapping a room zooms to it and opens it.
Text never gets smaller than 11 px on screen, and every piece of furniture has a hit area of at least 44 px, however
small it is drawn. The plan keeps its size while you zoom, so the page doesn't jump. At the fitted view a finger
still scrolls the page past the plan. Rooms and furniture are buttons: Tab reaches them, Enter or Space opens them,
and their names say what's on them ("Desk, Room 1, 3 things"). Heat (where a thing probably is) is four colour steps,
so a low chance is still visible, in both themes.

**The place opens where you can see it.** On a phone or tablet (under 1100 px) the place opens in a sheet along the
bottom with its name and a 44 px ×. Tap the name to fold it to one line ("Desk · 3 things") and look at the plan
again; tap another piece of furniture and the sheet shows that one. Back (or Esc, or ×) closes it, and the place is
in the address (`#/map?place=room-1-desk`), so a link opens it. On a computer it sits beside the plan and stays in
view while you scroll.

**One list, one line per thing.** The panel has one group per spot (Top shelf, Desk top, Drawer 1), top to bottom,
each thing on one line with **✓ Still here**, **✕ Not here** and **⋯**, which opens "Move to…": a searchable list with
this place's spots first, then the rest of the room, then every place, then Away. **All still here** confirms a
whole shelf, and **Confirm all 13** in the header confirms everything in the place, each as one change with Undo.
The heading says "In it" for a bag, a drawer or a wardrobe and "On it" for a desk. The path is clickable
("Room 1 › Desk"), search time reads "Quick to check (~20 s)", the photo's ‹ › are 44 px buttons on the photo (and a
swipe works), and the place's note shows under its name with **Add a note**. The form at the bottom reads
"Desk itself" and **Put it here**. The full page (`#/place/…`) keeps the front view drawing beside the list.

**Places you can move and delete.** On the Places page each place has a **⋯** menu: **Rename** (in place, Enter
saves), **Move to…** (a piece of furniture to another room, a spot to another piece of furniture), **Delete** (it
says what still uses the place: "Gym is still in use: the routine Gym moves things here") and **Show on map**. Pressing a
place shows it right under its room, scrolled into view. Moving keeps the furniture's things on it and its spots
with it; on the plan it keeps its size and its spot in the room (its distance from the room's top-left corner), and
if it doesn't fit in the new room it's taken off the plan until you draw it again, and the message says so.

**An editor with the basics.** In **Edit layout**, the selected box has 8 handles (corners and edge middles). An
inspector beside the plan (below it on a phone) has the name, x, y, width, depth, height and elevation in metres,
**⟳ 90°** (turns it about its centre; turning a room turns its furniture with it), **Duplicate** and **Delete**.
**Undo** and **Redo** (⌘/Ctrl+Z, Shift+⌘/Ctrl+Z) step through your unsaved edits, arrow keys nudge the selected box
5 cm (Shift: 50 cm), and a box that overlaps another or sticks out of its room is outlined red and dashed with a
sentence saying which. Counts are hidden while you edit, and the size shows under the selected box.

**A calm 3D view.** The renderer and camera are made once. The scene is rebuilt only when the plan's shape or heat
changes, photo point clouds are loaded once per map build, and the camera moves only when you pick something to
look at, so "Still here" in the 3D drawer leaves your angle and zoom alone. **⤢ Fit**, **⌂ Top**, **+** and **−**
(44 px) sit on the view, Fit allows for a portrait screen, and the camera glides there (instantly with reduced
motion). Floors are clickable, "Look at" lists rooms and furniture, and **Open** opens the one you're looking at, so
the keyboard can reach every place. Furniture labels show only in the room you're looking at, and the help line
says "pinch" on a touch screen.

## API
| Call | What |
|---|---|
| `PATCH /api/locations/{id}` | also takes `{parent}`. A piece of furniture (zone) goes into another room, a spot onto another zone; rooms and away places stay at Home. 422 `invalid_parent` when the kinds don't match, when the target is the place itself or inside it, or `parent` is `null`; 409 `protected` for Home and Elsewhere; 404 for an unknown target. One commit `place: move Desk → Study` (kind `plan`). The place keeps its id, its things and its spots. Its box moves with its parent: the same offset from the new parent's top-left corner (and elevation for a spot), pulled inside when it pokes out; spots with boxes move by the same amount. When the new parent isn't drawn, or the box is bigger than it, the boxes are cleared and the answer has `warnings: [{place, reason: "geometry_cleared", detail}]` |
| `POST /api/places/{id}/confirm` | `{items?: [ids], spot?: id}`: "everything here is still here". One commit `seen: 5 items @ Wardrobe` (kind `move`; one thing: `seen: Navy polo @ Room 1 / Wardrobe / Hanging rail`) with a sighting for each thing at the spot it was last seen in, now. With no `items`, every thing last seen in the place (or in `spot`, which must be inside it). A thing last seen anywhere else is 422 `not_here` (nothing is written); nothing to confirm is 422 `nothing_here`; Home is 422 `too_vague`; at most 200 things. Answers `{count, commit, items}`, and the commit can be undone (028) |
| `GET /api/places/{id}/view` | also `preposition` (`"in"` for rooms, away places, and furniture or spots named like a bag, box, drawer, wardrobe, cupboard, cabinet, basket, case, closet, chest or pocket; `"on"` otherwise) and `crumbs: [{id, name}]` from Home to the place |
| History | "You moved the place Desk to Study"; a confirm reads "You saw 5 things still at the wardrobe, Room 1" |

## Scenarios

### SC-031-01 Move a zone to another room
Given the Desk (drawn, with a top shelf drawn on it) in Room 1, and a drawn Study big enough for it
When  `PATCH /api/locations/room-1-desk {parent: "study"}`
Then  HEAD advances by one commit, `place: move Desk → Study`, of kind `plan`, and History says "You moved the place Desk to Study"
And   the Desk's parent is `study`, its id and spots are unchanged, the things on it are still on it, its box keeps its
      size and its offset from the room's corner, and its top shelf's box moved by the same amount
And   moving it into a room too small for it clears its box and its spots' boxes and answers a `geometry_cleared` warning
And   `World.rebuild()` reproduces `Store.snapshot()`

### SC-031-02 Invalid moves are refused
Given the sample home
When  `PATCH /api/locations/room-1-desk-drawer-1 {parent: "room-1"}` (a spot under a room), or
      `PATCH /api/locations/room-1 {parent: "room-1-desk"}`, or `{parent: null}`, or `{parent: "nowhere"}`
Then  422 `invalid_parent` (404 for the unknown place), and HEAD is unchanged

### SC-031-03 Confirm everything in a place
Given the things last seen in the Wardrobe (on its top shelf and its hanging rail)
When  `POST /api/places/room-1-wardrobe/confirm {}`
Then  one commit `seen: N items @ Wardrobe` of kind `move`, each of those things has a new sighting at its own spot,
      `last_seen.at` is now, things elsewhere are untouched, and History says "You saw N things still at the wardrobe, Room 1"
And   undoing the commit puts every `last_seen` back

### SC-031-04 Confirm one spot and refuse outsiders
Given the Wardrobe's top shelf with its things
When  `POST confirm {spot: "room-1-wardrobe-top-shelf"}`
Then  only the things on the top shelf get sightings
And   `POST confirm {items: ["house-keys"]}` (House keys are in the Hall) is 422 `not_here`, a spot outside the place is
      422, Home is 422 `too_vague`, an empty place is 422 `nothing_here`, and in each case HEAD is unchanged

### SC-031-05 Place view preposition and crumbs
Given the sample home
When  `GET /api/places/bag/view` and `GET /api/places/room-1-desk/view`
Then  the Bag's `preposition` is `"in"`, the Desk's is `"on"` and its `crumbs` are Home, Room 1, Desk (no parent twice);
      the Wardrobe and its Drawer-like spots are `"in"`, a room is `"in"`

### SC-031-06 Plan usable on a phone (manual)
Given 390 px and the Map's floor plan
When  pinching into Room 1 (or tapping it) and tapping the Desk
Then  the bottom sheet opens with the Desk's things, Back closes it, every handle and box in Edit layout has a hit area
      of 44 px or more, labels are at least 11 px, and ⤢ Fit shows the whole home again; at the fitted view a finger
      over the plan still scrolls the page

### SC-031-07 3D keeps the view after a write (manual) (retired by 048)
Given the 3D view orbited to a custom angle with the Desk's drawer open
When  **Still here** is pressed in the drawer, and then the drawer is closed
Then  the camera's angle and zoom are unchanged and the point clouds don't flash; ⤢ Fit frames the whole home on a
      portrait phone without cropping a room

### SC-031-08 Inspector editing with undo (manual)
Given Edit layout with the Desk selected
When  its width is typed as 1.40 and ⌘/Ctrl+Z pressed
Then  the box is back to its earlier width (Redo brings 1.40 back); Save writes one plan commit; dragging it over the
      Nightstand outlines it red and dashed with "Desk overlaps Nightstand"; ⟳ 90° swaps width and depth about the centre

### SC-031-09 Plan editing maths
Given the pure helpers in `web/src/lib/planEdit.ts`
When  a box is resized by each of its 8 handles, turned 90°, nudged, checked for overlaps, and edits are undone and redone,
      and the view is zoomed about a point and fitted to a box
Then  the opposite edges stay put and sizes never go under 10 cm, turning keeps the centre (and turns children about it),
      overlaps need more than 5 cm both ways (as on the server), undo and redo walk the snapshots, and a zoom keeps the
      point under the fingers in place (vitest)

### SC-031-10 Place words and the soft address
Given `web/src/lib/placeWords.ts` and `softChange` in `web/src/lib/route.ts`
When  a search time, a group heading or a Move-to list is put together, and the address changes
Then  20 s reads "Quick to check (~20 s)", a bag's heading "In it", a desk's "On it", "Move to…" lists Here, then the
      rest of the room, then everything else and Away without the current place; and a change of only `?place=` on the
      same page is soft (no remount), any other change isn't; closing the sheet goes Back only when Back would take
      away nothing but `?place=` (not after a tab or "Where's…" change); and a ⋯ menu opens towards the side of the
      screen with room for it (vitest)

### SC-031-11 Places page actions (manual)
Given the Places page at 375 px in light and dark themes
When  the Desk's ⋯ menu is used to Rename it, Move it to the Living room, and Delete a spot that a list uses
Then  rename happens in place with Enter, the move answers with one change, the delete dialog says what uses the spot,
      and pressing a place shows it right under its room, scrolled into view; no window.prompt anywhere

### SC-031-12 One-line rows and Confirm all (manual)
Given the Wardrobe's sheet on a phone
When  **All still here** is pressed for the top shelf, then **Undo**, then **Confirm all** in the header
Then  each makes one change with Undo, every thing is listed once on one line, focus stays on the row after a write,
      and **⋯** → "Move to…" can move a thing to the Kitchen counter
