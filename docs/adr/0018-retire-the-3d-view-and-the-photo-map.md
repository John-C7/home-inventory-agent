# ADR-0018: Retire the 3D view and the photo map

**Status:** accepted · **Date:** 2026-10-03 · **Supersedes:** ADR-0005 (monocular photo map)

## Context
Iterations 2–4 built a three.js dollhouse (014) and a photo map (015, 019, 022): room photos, a local depth model (Depth
Anything V2 Small, 99 MB), Manhattan shift recovery, walls, a top-down tint under the plan, poses that follow their room.
It was the most code (≈1,800 lines of Python, 460 of TypeScript, three.js at ~500 kB), the slowest tests, and the most rules
(SC-040-27: any change that moves a room's box carries its photo poses in the same commit). The owner asked to remove it:
"just keep the 2D map how it is now". What people use is the plan, the place sheet and Where's… on it.

## Options
1. **Hide the tabs, keep the code.** Cheap, but every plan change still carries poses and the tests still pay for it.
2. **Remove the code; keep the history readable.** Delete the modules, endpoints and tests; stop reading `scans/` in
   `rebuild()`; drop the `scans` projection table (schema 8). Old `scan:` commits still render as sentences, and backups
   still include the photos they name, because they're part of that history.
3. **Rewrite history to drop `scans/`.** Against ADR-0002 and ADR-0013: history is never rewritten.

## Decision
Option 2. Item photos and event photos (`/api/photos`, `/api/events/photo`) stay: they are evidence, not a map.

## Consequences
- The map is one plan. `PlanSvg` loses its `place` mode, photo layers and cameras; `save_plan` answers `changed`, `commit`,
  `warnings`.
- `data/maps/` and `data/models/` are no longer read; owners can delete them. `make depth` and `lastseen models` are gone.
- Specs 015, 019 and 022 are marked retired; single scenarios elsewhere are tagged `(retired by 048)` and skipped by
  `scripts/check-scenarios.sh`.
- Accurate 3D, if it comes back, is the multi-view route of spec 012 (perception, phase 8), not this one.

## Revisit when
Spec 012 (splats) is built and wants a viewer, or a phone app can capture room geometry with its own depth sensor.
