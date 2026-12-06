# 031 plan: map and places on a phone

| Piece | Where |
|---|---|
| `update_location(…, {parent})`: kinds, protected places, no cycles; boxes carried with the parent (offset from its corner, pulled inside), spots moved by the same amount, else cleared with a `geometry_cleared` warning; `place: move Desk → Study` | `backend/lastseen/service.py` (under `_mutate_list`, B-02), `backend/lastseen/plan.py` (`carry_box`, pure) |
| `LocationPatch.parent` | `backend/lastseen/api.py` |
| `confirm_place(id, {items, spot})`: one `_write_sightings` commit, `seen: N items @ Wardrobe`; `not_here`, `nothing_here`, `too_vague` | `backend/lastseen/placeview.py` (`PlaceViewMixin`), `POST /api/places/{id}/confirm` in `api.py` (`ConfirmIn`) |
| `place_view`: `preposition` (`placeview.preposition`, pure), `crumbs` | `backend/lastseen/placeview.py` |
| Diary: "You moved the place Desk to Study", "You saw 5 things still at the wardrobe, Room 1" (the confirmed place is the deepest common place of the commit's places that has the subject's name) | `backend/lastseen/history.py` |
| Plan maths, pure + vitest: 8-handle resize, turn 90° (with children), nudge, overlap and outside checks, undo/redo stack, zoom about a point, fit a box, clamp | `web/src/lib/planEdit.ts` |
| Place words, pure + vitest: search time, group heading, "Move to…" options | `web/src/lib/placeWords.ts` |
| Soft address changes: `?place=` changes on the same page don't remount it; `pushParam` makes a history entry so Back closes the sheet | `web/src/lib/route.ts` (`softChange`, `pushParam`, `useRoute` listens to `popstate` and its own event) |
| PlanSvg: viewBox zoom/pan (pinch, Ctrl/⌘+wheel, drag), +/−/Fit, tap a room to zoom, screen-sized handles, hit rects and labels, 8 handles on the selected box, `overlap`/`outside` classes, counts hidden and size of the selected box in edit mode, rooms and zones as keyboard buttons, `data-heat` steps | `web/src/components/PlanSvg.tsx`, `web/src/styles/pages.css` |
| PlanInspector: name, x/y/w/d/h/z, ⟳ 90°, Duplicate, Delete, Undo/Redo, problems | `web/src/components/PlanInspector.tsx` |
| Shared place dialogs: delete (with what uses it, inline), move to another parent | `web/src/components/PlaceDialogs.tsx` |
| Menu button (⋯): `role=menu`, arrow keys, Esc returns focus | `web/src/components/ui/Menu.tsx` (exported from `ui.tsx`) |
| Map: the place sheet (bottom under 1100 px, foldable; beside the plan above), `?place=` with Back; edit mode with the inspector, undo stack, keyboard; 3D tab with Look at (rooms and furniture), Open, pointer-aware help | `web/src/pages/Map.tsx`, `web/src/components/PlaceSheet.tsx` |
| PlaceView: top-level `ItemRow`, one group per spot with one-line rows and Move to…, All still here / Confirm all with Undo, preposition heading, clickable crumbs, "Quick to check", 44 px photo buttons and swipe, notes with Add a note, "Desk itself" / Put it here | `web/src/components/PlaceView.tsx` |
| Places: ⋯ menu (Rename in place, Move to…, Delete, Show on map), the place shown under its room and scrolled into view | `web/src/pages/Places.tsx` |
| House3D: renderer once, content rebuilt on a geometry+heat key, point buffers cached by room + build, frame only when the focus changes, aspect-aware fit with a 400 ms glide, Fit/Top/+/− buttons, pickable floors, labels for the focused room | `web/src/components/House3D.tsx` |
| InlineText: `startOpen` and `onDone` (the Places page opens it from a menu) | `web/src/components/ui/InlineEdit.tsx` |

## Decisions
- **A moved box keeps its place in the room, not its coordinates.** Boxes are in one home frame, and a zone must fit
  inside its room, so the old coordinates can never fit a different room that doesn't overlap the old one. "Keep the
  geometry" therefore means: the same size at the same offset from the new room's top-left corner, pulled inside when
  it pokes out. Only a box bigger than the new room, or a room that isn't drawn yet, loses its box (with a warning),
  and its spots' boxes go with it so nothing points into the old room.
- **Moves are limited to one level.** Rooms and away places can only be at Home, so only furniture and spots move.
  The kinds already rule out cycles; the service checks "not itself or inside it" anyway.
- **Confirm is a sighting per thing at its own spot.** "All still here" on the Wardrobe re-records each thing where it
  was (top shelf, hanging rail), not at the wardrobe, so nothing loses precision. It goes through `_write_sightings`,
  so the commit is an ordinary `move` commit: the locator, History and Undo (028) need nothing new.
- **The sheet is not modal.** On a phone you tap furniture on the plan while the sheet is open, so it's a fixed
  panel (`aside`, labelled by its heading), not a `<dialog>`: focus moves to its heading when it opens and back to the
  plan when it closes, Esc closes it, and it folds to one line. Above 1100 px it's a sticky column beside the plan.
- **Back closes the sheet without reloading the page.** The router remounts a page on every address change. A change
  of only `?place=` on the same page is "soft": the route updates its params but keeps `nav`, so the map keeps its
  zoom, edits and 3D camera. Opening a place pushes one history entry (`pushParam`); switching place replaces it.
- **Ctrl/⌘ + scroll zooms, a plain scroll scrolls the page.** Taking the wheel would trap the page on a computer. A
  trackpad pinch sends Ctrl + wheel, so it zooms too.
- **The plan has a fixed height while it's on the Map** (`clamp(16rem, 62dvh, 40rem)`), so zooming changes the
  viewBox, not the page layout. At the fitted view the plan lets the browser scroll vertically (`touch-action: pan-y`),
  so a phone can scroll past it; once zoomed, a finger pans the plan.
- **The editor's undo is local.** Unsaved drafts are snapshots on a client stack (on pointer up, per field session, per
  nudge). Name changes, Duplicate and Delete are written at once, as their own commits, and aren't on that stack.
- **3D labels:** room names always; furniture names only inside the room you're looking at, or, with "Where's…", the
  likely places (so the answer is still readable from the whole-home view).

## Deviations
Against the iteration-5 plan (plan-draft, slice 031):
- **A moved box is carried, not kept.** The plan said "keep the geometry when it still fits inside the new parent,
  else clear it". Boxes are in one home frame, so a box in Room 1 never fits inside a Study drawn elsewhere and would
  always be cleared. It keeps its size and its offset from the new room's top-left corner instead, pulled inside when
  it pokes out (`plan.carry_box`), and is cleared only when it's bigger than the new room or the room isn't drawn.
- **Moves are one level.** Rooms and away places can't move (they live at Home), so only furniture (into another
  room) and spots (onto other furniture) move. Moving a spot keeps its height above its furniture's bottom too.
- **Confirm refuses more than outsiders:** `nothing_here` (an empty place), `too_vague` (Home), a spot outside the place
  (422 `validation_error`), an empty `items` list, and more than 200 things. A single thing gets the usual one-thing
  subject (`seen: Navy polo @ Room 1 / Wardrobe / Hanging rail`).
- **`preposition` knows more words** (cabinet, basket, case, closet, chest, pocket, locker, bin) and rooms are "in".
- **The place sheet is our own non-modal `PlaceSheet`, not 027's `<Sheet>`.** `Sheet` is a modal `<dialog>`, and on a
  phone you tap other furniture while the place is open. Back closes it through a soft address change (`softChange`,
  `pushParam` in `route.ts`), so the map keeps its zoom, unsaved edits and the 3D camera.
- **Only Ctrl/⌘ + wheel zooms.** A plain wheel scrolls the page (taking it would trap the page on a computer); a
  trackpad pinch arrives as Ctrl + wheel. A drag anywhere pans once zoomed in, not only on empty grid; at the fitted
  view the plan lets the page scroll (`touch-action: pan-y`).
- **Handles are 12 px squares with 44 px hit squares**, not 22/pxPerM; furniture hit rects are at least 44 px; labels
  are 14 px (rooms) and 12 px (furniture) on screen; a furniture name that doesn't fit is drawn below it when zoomed in
  and is otherwise in its accessible name and tooltip.
- **"Move to…" on the Places page is a dialog** with a Combobox of valid parents (`PlaceDialogs.tsx`, shared with the
  inspector's Delete), and the ⋯ menu is a new `MenuButton` in `components/ui/Menu.tsx`.
- **New files the plan didn't list:** `web/src/lib/planEdit.ts`, `web/src/lib/placeWords.ts` (with vitest, SC-031-09/-10),
  `web/src/components/PlaceSheet.tsx`, `PlaceDialogs.tsx` and `ui/Menu.tsx`. The backend tests live in one file,
  `backend/tests/test_map_and_places.py`, instead of being spread over three.
- **Also in the address:** the Photos tab's room (`?tab=photos&room=…`), besides tab, item and place.
- **The 3D view has an "Open it" button** beside Look at, so the keyboard can open any place without picking a mesh.
- **Focus after a write:** a busy button is disabled, which drops the focus, so Still here, Not here, All still here and
  Confirm all put it back on the button when the write is done; the ⋯ menu returns the focus to its button before an
  action opens a dialog, and the Places page returns it to the place's name after Rename.
- **Verification fixes:** closing the sheet goes Back only when Back would take away nothing but `?place=`
  (`pushParam` stores the address it left, `pushedHere`/`sameWithout` in `route.ts`); after a tab or "Where's…"
  change it drops `?place=` in place, so × no longer switches the tab back or clears the item. The ⋯ menu opens
  towards the side with room (`lib/popover.ts` `menuSide`), so a room's ⋯ near the left edge of a 375 px phone no
  longer pushes the menu off the screen. A spot drawn on furniture that isn't drawn says "off the plan for now"
  instead of "bigger than" when it moves.
- `locator.py` is untouched.

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- A whole home shown small (a phone, under 45 px a metre, not zoomed) no longer draws the 44 px furniture hit areas: in Room 1 they covered nearly the whole room, so "tap a room to zoom in" opened the Nightstand or the Wardrobe instead. There a room tap now only zooms (the sheet would cover the plan before you could tap its furniture); tapped again once close, it opens. Once zoomed, the hit areas are back. Desktop is unchanged (k ≥ 45).
- A furniture name drawn under its box is left out when it would overprint another name or box ("Entry table 36%Shoe rack" in lost mode on a phone); the place to look now and the selected box keep theirs, the others keep their accessible name and tooltip. The scale bar's "1 m" has the same halo as the other labels.
- Place view: "Found it here" under "Probably here too" was squeezed to a 44 px icon slot in a narrow sheet with its words spilling out ("ound it here"); only buttons with an icon and a `.btn-label` shrink now. "last seen Side table of the sofa" reads "last seen at the side table of the sofa, Living room" (`placeWords`).
- Move dialog: the combobox was inside its `<label>`, so its name was "Room Show the list"; the label now points at it with `htmlFor`. The toast says "What's on it moved too." only when something was on it.
