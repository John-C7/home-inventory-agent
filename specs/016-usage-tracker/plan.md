# 016 plan: usage tracker

| Piece | Where |
|---|---|
| Write path (uses, retractions), windows, streak, read models | `backend/lastseen/usage.py` (`UsageMixin`) |
| Quick parser, place matcher | `backend/lastseen/quick.py` (`QuickMixin`) |
| Projection | `store.py`: table `uses(id, item, used_at, day, retracted, doc, commit_sha)`, indexed by `(item, used_at)` and `day` |
| Rebuild | `World.rebuild()` reads `uses/`. Retraction records flip `retracted` after all uses are inserted |
| Staleness + unused queue | `World._stale()`, `World.organise()` |
| UI | `pages/Today.tsx`, `components/QuickLog.tsx`, `ItemPage` (UsagePanel, "Used it today"), `Organise` (unused queue) |

## Decisions
- **Append-only retractions, not deletions.** `git log -p uses/` stays a true diary ("I logged it, then undid it"), and `record_commits` still maps each record to the commit that added it.
- **The local day is computed at write time.** The day is part of the projection and the file path, so a machine moving time zones keeps old days where they were.
- **Habits are counted, not learned.** A frequency over 28 days with the same weekday counted double is transparent and good enough for sorting tiles. A learned model belongs to 010's locator work, if ever.
