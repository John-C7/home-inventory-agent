# 047 plan: Get started

| Piece | Where |
|---|---|
| `World.create_places(rows)`: one commit, parents by key or id, reuse by name under the same parent | `backend/lastseen/service.py` |
| `World.is_sample()`, `World.leave_sample()` (set the repo aside, start empty), `sample_marker` in `data/config/sample.json` | `backend/lastseen/service.py` |
| `seed(world, rhythm=True)`: `rhythm_runs()` replaces `ROUTINE_RUNS`; writes the marker | `backend/lastseen/seed.py` |
| Diary: "You set up N places" | `backend/lastseen/history.py` |
| `POST /api/setup/places`, `POST /api/setup/leave-sample`; `/api/summary` gains `sample`; `/api/admin/seed` and `lastseen seed` use the rhythm | `backend/lastseen/api.py`, `cli.py` |
| Tests | `backend/tests/test_get_started.py` |
| Templates and pure steps (+ vitest) | `web/src/lib/setup.ts`, `setup.test.ts` |
| Get started page; Find opens it once and shows the sample note; nav, palette, `flag` icon, styles | `web/src/pages/GetStarted.tsx`, `pages/Find.tsx`, … |

## Decisions
- **Three commits, not one.** Places, things (bulk add, already undoable) and routines each use the verb they always had;
  stopping halfway leaves a consistent home. Only places needed a new batch call.
- **The sample marker lives outside the world repo** (`data/config/`), because it describes this folder, not your history;
  backups never carry it (ADR-0016). A home restored from a backup is never "the sample".
- **Set aside, never delete** (like B-06's recovered files): `shutil.move` of the repo, then a fresh world in the same `World`.
- Tests keep the old five-run sample (`seed(world)`); the dashboard and `make seed` use the steady week.

## Deviations
- Get started doesn't draw rooms on the plan: the plan suggests a layout for undrawn rooms already (014).
