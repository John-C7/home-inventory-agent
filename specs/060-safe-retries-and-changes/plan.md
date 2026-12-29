# 060: Plan

1. `worldrepo.py`: `Op`, and `as_op()` for the time of one request. `transaction` writes the id to `ops/YYYY/MM/DD.jsonl` in the same commit.
2. `savegate.py`: `_not_again` looks the id up, with both locks held and SQLite caught up.
3. `store.py`: a table `ops`, filled by a save, by catching up and by a rebuild. `commits_since` reads the commit index.
4. `changes.py`: the answer to "what changed", the check of `base`, and the answer to a retry.
5. `api.py`: the header, `GET /api/changes`, `base`. `phone_api.py`: the published description.
6. `record_checks`: several things not in one place are one commit.

## Deviations
- **A hash of the request is kept with the id.** Not in the design. Without it, a mistake in the app could lose a change without anyone noticing.
- **The journal import and the admin routes refuse the header:** they save one commit per line, and the journal knows its own lines already.
- **Typed sentences have no "when it happened".** They're previewed first, so they need the computer anyway. A tap has `seen_at`.
