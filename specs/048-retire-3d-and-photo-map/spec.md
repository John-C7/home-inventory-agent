# 048: Retire the 3D view and the photo map; keep the 2D plan

**Repo:** lastseen   **Status:** done (iteration 6). SC-048-04 is checked by hand   **Date:** 2026-10-03
**Retires:** 014's 3D view (SC-014-12), 015 (photo map), 019 (map quality), 022 (map structure), 023's photos
(SC-023-03), 031's 3D camera (SC-031-07) and 040's photo poses (SC-040-27 and the photo cases of SC-040-03 and -13)

## Why
"Remove those 3D renderings, it's an unnecessary feature, and even remove the photo overlay. Just keep the 2D map how it is
now." The 3D view (three.js, ~500 kB) and the photo map (a 99 MB depth model, numpy maths, poses that have to follow rooms)
were the heaviest parts of lastseen and the least used; every plan change had to carry photo poses with it.

## What changes
- **Map** is the floor plan only: no tabs, no "Show the photo map as", no camera markers. Where's…, zoom, the place sheet and
  the editor are unchanged. Old links with `?tab=3d` or `?tab=photos` open the plan.
- **A place** shows its spots, the front view and a room's furniture, without photos or outlines.
- **Gone:** `/api/map/*`, `lastseen models`, `make depth`, the `depth` extra, three.js, `depth.py`, `mapping.py`,
  `scans.py`, the `scans` projection table (schema 8), poses carried by plan saves, "photos" as a reason a place is in use.
- **Kept:** item photos and photos on events (`/api/photos`, `/api/events/photo`); older `scans/` files and `scan:` commits
  stay in history (nothing is rewritten), still read as sentences in History, and their photos are still backed up.

## Scenarios

### SC-048-01 An older world with photo-map data opens and rebuilds
Given a world with a `scans/Study.yaml` from a `scan:` commit
Then  it rebuilds to the same projection twice, which has no scans, the schema is 8 or later, its commit still reads "You added 1 photo of Study", and the file is still in git

### SC-048-02 The plan and the place view carry no photo data, and the photo map's endpoints are gone
Then  plan rooms have no `shots` or `map`, the place view no `photos` or `topdown`, and a plan save answers only `changed`, `commit` and `warnings`
And   `/api/map/status`, `/api/map/rooms/…`, `…/topdown.png`, `…/points.bin` are 404 and building a map isn't possible

### SC-048-03 Photos no longer hold a place or move with a room
Then  moving a room with old photos commits only `locations.yaml`, and the room can be deleted

### SC-048-04 The map in the browser (manual)
At 1280 and 390 px: one plan, no tabs; Where's…, zoom, the place sheet and Edit layout work as before
