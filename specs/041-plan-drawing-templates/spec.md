# 041: Draw your home, and start from templates

**Repo:** lastseen   **Status:** in progress   **Date:** 2026-12-26
**Depends on:** 014 (plan), 028 (undo), 031 (zoom, editor), 040 (B-17 to B-19), 047 (`create_places`)
**Decisions:** ADR-0022

## Why
A room or a piece of furniture could only be made on the Places page, by name, and then found on the plan as a
dashed guess and dragged into shape. Three screens and three commits for "there's a desk by the window". A desk with
three shelves took five.

## What you get
**Draw it.** On the Map, **Add to plan** opens a small bar: **Room** or **Furniture**. Drag on the plan and a box
follows your finger or mouse. Its edges snap to the walls and furniture already drawn when they come close (a line
shows what it snapped to), and to 5 cm otherwise. Its size shows beside it as you draw ("3.20 × 2.80 m"). Let go, say
what it is, and it's saved: one change, with Undo. Furniture goes in the room it was drawn over and is kept inside its
walls. Two fingers still zoom and pan.

**Or start from a template.** **Templates** has furniture ("Study desk with 3 shelves", "Kitchen counter with 3
drawers", "Wardrobe with 4 sections"), whole rooms, and, for an empty plan, small homes. One press puts it in the first
free stretch of wall, spots included. That's also the way to do it without drawing, from a keyboard.

**One change, and it can be taken back.** However many places a template makes, it is one commit
(`place: add Study desk with 3 spots`). Undo removes exactly those places. If you've put something in one of them since,
Undo says so and changes nothing.

## API
| Call | What |
|---|---|
| `POST /api/plan/places` | `{label, places: [{key, name, kind, parent?, geometry?}]}`: rooms, furniture and spots in one commit. `parent` is a place id or an earlier row's `key`. A room or a piece of furniture needs `geometry`; a spot's is optional. A name already used beside it gets a number ("Desk 2"): unlike Get started, a second desk is a second desk. Furniture added to a room that is only suggested saves the room's suggested box in the same commit. Answers `{commit, label, created, ids, spots, warnings}`; `warnings` are the overlaps of `PUT /api/plan`. All or nothing: 422 `outside_parent`, `parent_not_on_plan`, `invalid_parent`, `validation_error` |
| `POST /api/commits/{sha}/undo` | also takes a `place: add …` commit: a new commit `undo place: add …` without the places it made. 409 `location_in_use` when a thing, a home, a routine, a list, a loan or a newer place needs one of them |

## Scenarios

### SC-041-01 A template is one commit with its boxes and spots
Given a drawn room
When  `POST /api/plan/places` sends a desk with three spots
Then  one commit `place: add Study desk with 3 spots` is written, every place has its box, and History says so in words
And   `rebuild()` equals `snapshot()`

### SC-041-02 Adding the same template twice makes a second one
Given a room that already has a Desk
When  a template named Desk is added to it again
Then  the new one is called "Desk 2" and the first is unchanged

### SC-041-03 Bad batches write nothing
Given furniture bigger than its room, a row with an unknown parent, a room without a box, or an empty label
Then  the answer is 422 naming the row or place, and there is no new commit

### SC-041-04 Furniture drawn in a suggested room keeps the room where it was
Given a room that was never drawn
When  furniture is added at a spot inside its suggested box
Then  the same commit saves the room's box too

### SC-041-05 A room drawn over another is saved with a warning
Given a drawn room
When  a new room is added that overlaps it
Then  it's saved, and `warnings` names both rooms

### SC-041-06 Undo takes back a template in one commit
Given a template that was just added, in a room it had to draw first
When  its commit is undone
Then  one `undo place: add …` commit removes exactly those places and the room's box, nothing else changes, a second undo is
      409 `already_undone`, and `rebuild()` equals `snapshot()`

### SC-041-07 Undo refuses while something needs one of the places
Given a template with a thing on one of its spots, or a newer place inside it
When  its commit is undone
Then  409 `location_in_use` names what's there, and nothing is written

### SC-041-08 Drawing snaps to walls, then to the grid
Given drawn walls and furniture
When  a corner comes within the snap distance of an edge
Then  it lands on that edge and says which; otherwise it lands on the 5 cm grid; a box dragged up and left is the same box

### SC-041-09 A template finds a free stretch of wall
Given a room with furniture along its walls
When  a template is placed in it
Then  its box is inside the room, against a wall, and overlaps nothing; when nothing fits, it says so

### SC-041-10 Every template is valid
Then  each template's spots are inside its furniture, its furniture inside its room, and no two overlap

### SC-041-11 Draw a room and add a template in the browser, on a desktop and a phone (manual)
Covered by Playwright in `web/e2e/plan.spec.ts`: draw a room with the mouse (and by touch), name it, see it on the plan, add a
furniture template, undo it.
