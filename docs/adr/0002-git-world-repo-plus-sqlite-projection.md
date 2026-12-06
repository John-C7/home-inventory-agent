# ADR-0002: git world repo as the source of truth, SQLite as a projection

**Status:** accepted   **Date:** 2026-09-30

## Context
The product needs a full, inspectable history of where every item has been, with version ids you can point to ("version 0e0abd6"). It also needs fast lists, counts and search.

## Options
| Option | Pros | Cons |
|---|---|---|
| **git repo + rebuildable SQLite projection** | Human-readable history, diff/blame/log for free, commit + blob ids as versions, backup = `git clone`, event-sourcing shape | Two stores to keep consistent. git subprocess cost per write (~20 ms per call) |
| Temporal tables in SQLite/Postgres | One store, transactional, fast | You build your own history UI. No free diffs. Versions are opaque row ids |
| Append-only event log in SQLite | Proper event sourcing | Loses git's tooling and the "blob id" the product shows |

## Decision
git first, projection second. The projection can always be deleted and rebuilt (`make rebuild`, SC-003-05). Commits are one change each, in fixed-order YAML/JSONL so diffs read like a changelog.

## Consequences
- Every write is a real commit. Seeding ~90 commits takes ~10 s. Fine for a household.
- Only the service writes to the repo. Hand edits are allowed but trigger a rebuild on the next start (HEAD ≠ projection head).
- A remote (a private GitHub repo) gives offsite backup and multi-device sync later.

## Revisit when
Multiple concurrent writers (household members on several devices writing at once) or >100k sightings/year.
