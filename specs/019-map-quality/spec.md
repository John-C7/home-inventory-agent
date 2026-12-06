# 019: A cleaner photo map (fixing the distortion in 2D and 3D)

**Repo:** lastseen   **Status:** retired by spec 048 (built in iteration 3; the code and its tests were removed)   **Date:** 2026-10-01
**Depends on:** 015 (photo map), 014 (plan and 3D view)

## Why
On a real photo, the iteration-2 map looked distorted in both views. Measuring it showed that the room's geometry was fine: walls vertical, floor flat, ceiling at 2.4 m. Five rendering problems were to blame:

| What you saw | Cause | Fix |
|---|---|---|
| Stripes and gaps across the bird's-eye floor, worse far from the camera | Every pixel was pushed forward onto the floor; far away, neighbouring pixel rows land more than 2 cm apart | **Draw the floor backwards**: project each 2 cm floor cell into each photo and take its colour if that bit of floor is visible there |
| Smears and streaks running towards the camera along door frames and furniture edges | The network blends the depths of a near and a far surface at their edge ("flying pixels") | **Drop depth edges**: pixels whose depth jumps by more than 5% to a neighbour, grown by one pixel |
| Walls and windows painted over the floor; points towering over the 1 m dollhouse walls | Everything up to 2 m (and the ceiling up to 2.6 m) was drawn | A **cut height** (1 m / 2 m / none) that slices walls, furniture and points alike; furniture splats are sized by viewing angle |
| The photo's room sticking out of the drawn room, and the map going out of date after moving the room | Points weren't clipped, the build key didn't include the room's box, and photo poses stayed put when the room moved | Clip the 3D points to the room (+30 cm); **a moved room carries its photos** in the same commit, then re-lifts from the depth cache |
| Floor points missing in 3D | The opaque floor slab's top sat exactly at z = 0, hiding the half of the floor points just below it | The slab sits 4 cm lower |

Also:
- **Headings a few degrees off are straightened.** Plan rooms are axis-aligned boxes, so the walls found in a photo should run along the plan's axes. Up to 12° is corrected automatically, and only in the derived map: git keeps the heading you placed.
- **Even thinning.** Points are thinned by voxel (1 cm, growing until under the cap), not at random, so there are no random holes.

## Scenarios

### SC-019-01 Depth edges don't smear into mid-air
Given the synthetic room's depth, box-blurred like a real network's output
Then  under 0.2% of points are more than 6 cm from a true surface, and at least 94% of pixels survive
And   without the edge filter, more than 1% float in mid-air

### SC-019-02 The bird's-eye floor is dense, and hidden floor stays unseen
Then  over 98% of the floor cells the photo truly sees (ground truth by ray casting) are opaque and have the floor's colours
And   over 95% of the floor hidden behind the table is transparent, and the table top has no gaps

### SC-019-03 A slightly wrong heading is straightened to the walls
When  a photo taken facing 270° is placed at 276°
Then  the build turns it by −6° (±1°), the wall is straight again, and git still says 276°
And   a heading 20° off is left alone (it might be a bay window or a slanted wall)

### SC-019-04 Moving a room carries its photos and rebuilds without new inference
When  I move a room 1 m to the right with its desk
Then  one commit changes both locations.yaml and scans/<room>.yaml, the photo stands 1 m further right, the map is rebuilt from the depth cache (no new inference), and the table proposal moved too
And   without a depth model the map is marked stale instead

### SC-019-05 Points stay in the room, evenly thinned
Then  every point in points.bin is within 30 cm of the room, a cap of 5,000 points still covers at least 85% of the 10 cm floor cells, and a photo that sees past the drawn room warns "…outside Study as drawn" while the "fit the room" proposal still sees everything

### SC-019-06 The plan knows when each map was built
Then  /api/plan's room `map` has `built_at`, which the browser uses to fetch a fresh bird's-eye image after a rebuild

### SC-019-07 3D cut, focus and photo markers (manual)
On Map › 3D, "Cut at 1 m / 2 m / No cut" slices walls, furniture and the photo points at the same height. "Look at" frames one room. A blue wireframe pyramid marks each placed photo. The floor of a photographed room shows its photo points.

### SC-019-08 Plan photo layer, scale and sizes (manual)
The plan has a "Photo layer" opacity slider (remembered per browser) and a 1 m scale bar. In edit mode each room shows its size ("4.60 × 3.80 m"). The Photos tab says when a photo was turned to line up with the walls.

## Non-goals
- Estimating the field of view from the right angles. On the real test photo the right-angle error barely changes between 50° and 90°, so it isn't identifiable from one photo. Use EXIF, or the metric model (015 open question).
- Aligning several photos to each other (011/012).
