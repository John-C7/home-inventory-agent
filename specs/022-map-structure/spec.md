# 022: The photo map as a map: walls, a wall snap, depth previews, HEIC

**Repo:** lastseen   **Status:** retired by spec 048 (built in iteration 4; the code and its tests were removed)   **Date:** 2026-10-01
**Depends on:** 015 (photo map), 019 (map quality)

## Why
After 019 the bird's-eye image was dense, but it still didn't look like a map of a room. The problems:
- The floor was a stretched photo texture.
- Walls came out as thick grey bands.
- A pier of wall was proposed as 2 m-tall furniture.
- Nothing lined the photo's walls up with the room you drew.

One photo's depth also isn't consistent across the frame. In the test photo, the back wall's left and right halves came out as two walls tilted +7° and −11°. Only structure (planes) and the room you drew can tidy that up.

## What changed
1. **Walls are segments.**
   - **Detection:** a 2D RANSAC line fit runs on the plan positions of points between 25 cm and 2.3 m. A line counts as a wall when its points span at least 1 m of height (a sofa front doesn't) and it is at least 40 cm long.
   - **Splitting:** a gap over 30 cm splits a wall into two segments (a doorway).
   - **Tolerance:** it grows with distance (2.5 cm + 1% of range), like the depth noise.
   - **Straightening:** segments within 15° of a plan axis are turned onto the axis and merged with collinear neighbours. Slanted ones (a bay window) stay slanted.
2. **Wall points never make furniture.** Points within 7 cm of a wall, as measured (not straightened), are removed before looking for furniture.
3. **Snap to the walls.**
   - **What it does:** it moves a photo, and rescales it if needed, so its axis-aligned walls land on the walls you drew.
   - **Scale** comes from the phone height. When a photo sees walls on both sides of an axis, the room's width gives a scale correction k (0.8–1.25). Points lift as `p = c + k·(p₀ − c)`.
   - **Move:** the move t is the length-weighted median of what each matched wall asks for.
   - **Matching:** walls further than 90 cm from a drawn wall aren't matched (an interior partition).
   - **When it's offered:** only when it would move the photo at least 5 cm or rescale it at least 3%, and keep you standing inside the room.
   - **Applying it** is one commit (the photo's pose), then a rebuild from the depth cache.
4. **A "Map" style on the plan**, the default. The floor the photos saw is a flat tint and the walls are lines (dashed when slanted). "Photo" shows the texture with an opacity slider; "Off" hides it. The style is remembered per browser.
5. **A depth preview per photo**, `GET /api/map/shots/{id}/depth.png`. Warm is near, cool is far, and dropped depth edges are transparent, so you can see why a map came out wrong.
6. **HEIC photos.** iPhone photos are HEIC, which Pillow can't read. On macOS they're converted with the built-in `sips` (metadata kept long enough to read the focal length and capture time, then stripped as always). Elsewhere you get a 415 that says to switch the camera to "Most Compatible".
7. `PIPELINE_VERSION` is 3. Each photo's map record gains its `camera` (rotation, centre, focal length), which the place view (023) uses to outline furniture in photos.

## Scenarios

### SC-022-01 The wall is one straight segment, and the table isn't a wall
Then  the synthetic room (blurred depth) gives exactly one wall: along x, within 4 cm of y = 0.3, over 2 m long
And   a segment 5.7° off the x axis is straightened, one at 45° is kept slanted, and two collinear pieces 20 cm apart merge

### SC-022-02 Wall points never make furniture
Then  the synthetic build finds one wall and exactly one piece of furniture, the table (matching the Desk zone), and points on the wall line are all "near a wall"

### SC-022-03 Snap moves and rescales a photo onto the drawn walls
Then  walls seen 3.2 m apart in a 3.6 m room give scale 1.125 and the matching move (−0.11 m, +0.15 m); a mid-room wall or only slanted walls give no snap
And   with the room drawn 30 cm short of the real wall, the build proposes dy ≈ −0.3. Snapping is one commit "scan: place photo 1 of Study", after which the wall sits at y ≈ 0, no further snap is proposed, and a second snap is 409 `nothing_to_snap`

### SC-022-04 Each photo has a depth preview
Then  before a build the preview is 404; after it, it's a W×H RGBA PNG whose bottom (near floor) is warmer than its top (the far wall)

### SC-022-05 HEIC is converted before metadata is read
Then  a HEIC upload is converted first, so its 35 mm focal length is still read; without `sips` the error is 415 and mentions "Most Compatible"
And   on macOS a real HEIC (made with `sips`) is stored as a JPEG of the same size

### SC-022-06 The plan as a map (manual)
The plan's photo layer has three styles:
- **Map** (the default): a tint for the floor the photos saw, dark lines for walls, dashed for slanted ones.
- **Photo**: the texture, with an opacity slider.
- **Off**.

The 3D view draws the walls as lines on the floor. The Photos tab shows each photo beside its depth preview. It also shows "Its walls are 79 cm too far right… Snap to the walls", which after a click moves the photo and rebuilds the map.

## Non-goals
- Doors and windows as plan symbols.
- Merging several photos' walls by optimisation. Segments are merged by rule; joint alignment needs 011/012.
