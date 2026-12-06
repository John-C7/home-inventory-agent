# ADR-0006: Structured commit messages and a commit index in the projection

**Status:** accepted · **Date:** 2026-10-01

## Context
Every change was already a commit, but commits could only be browsed as subjects, or per item file. The owner wants:
- a better commit history: filter by item, place, kind or day, and see what one commit did to each object;
- events: one moment moving many objects, as one commit.

Walking `git log -p` for every page view is slow and gets slower with time.

## Options
1. **Parse git on every request.** Always correct, but O(history) per page, and filtering by item means parsing every patch.
2. **A JSON blob in each commit message.** Machine-friendly, but unreadable in `git log`, and old commits don't have it.
3. **Git trailers plus an index in the SQLite projection.** Messages stay human (subject, one body line per object), with `Kind:`, `Event:` and `Items:` trailers that git itself understands (`%(trailers)`, `--grep`). A `commits` table is written on every commit (`WorldRepo.on_commit`) and recreated by `rebuild()` from one `git log -p` pass. Old commits get their kind from the subject's verb, and their items from the files and records they touched.

## Decision
Option 3. The index is a projection like everything else in SQLite: indexing never fails a write, and a `schema` meta key triggers one rebuild when the projection gains a table, so existing databases fill their index on first start.

## Consequences
- History filters and paging are a single indexed query, and paging uses the index's running number because many commits share a second.
- Per-object detail (`/api/commits/{sha}`) still reads git (`cat-file --batch` for each file's blob before and after). It's one commit at a time, so that's cheap.
- An event (spec 021) is just a commit whose trailers name it. Its sightings and item files are written in the same transaction, so each object gets its own blob in that one commit.

## Revisit when
- Several people share a home (013). Commit authors then matter, and the index needs an `author` column.
- The history passes ~100k commits. Then the rebuild's single `git log -p` pass should be streamed instead of read whole.
