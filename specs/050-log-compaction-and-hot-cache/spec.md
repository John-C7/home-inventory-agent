# 050: Space-efficient git log compaction and multi-tier hot state / query cache

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-05
**Depends on:** 003 (world repo + projection), 020 (commit index), 049 (mining log)
**Decisions:** ADR-0020

## Why
Every item sighting and edit creates a new git commit and loose git objects. Over months of daily home inventory updates, loose objects waste disk blocks and slow down per-item `git log` walks, while repeated queries ("where's my...", hot items, summary/organise reads) re-read SQLite even when nothing in `data/world` has changed.

## What you get
- **Lossless git packfile compaction & commit-graph (`WorldRepo.compact()`, `lastseen compact`, `POST /api/storage/compact`):** packs refs, delta-compresses repetitive YAML and JSONL revisions into a single packfile (`git repack -a -d --depth=50 --window=50`), and writes a changed-paths commit-graph so history and storage stay fast and compact without altering a single commit SHA or `Store.snapshot()`.
- **Storage telemetry (`GET /api/storage/stats`):** reports loose vs packed git object counts, `.git` physical bytes vs working-tree logical bytes, commit-graph presence, SQLite DB bytes, blob bytes, and live cache hit/miss metrics.
- **HEAD-keyed hot state & query cache (`WorldCache`):** pure in-memory thread-safe cache keyed by `head_sha` for hot state (`_evidence`, `category_tree`, `location_tree`, `_place_entries`, activity scores) and `(head_sha, time_bucket_10s, query, limit)` LRU for `search()` queries, invalidated immediately on every write or `_reload()`.
- **Hot items (`GET /api/items/hot`):** combines historical sightings, uses, lost-mode searches, pinned flag, and live access frequency into a ranked list of most commonly used and queried items with their current location state.

## Scenarios

### SC-050-01 Git compaction reduces loose objects without changing HEAD or snapshot
Given a world repo with loose commits and objects
When  `POST /api/storage/compact` (or `lastseen compact`) runs
Then  loose objects become 0, a packfile and commit-graph exist, `HEAD` is unchanged, and `rebuild()` reproduces `Store.snapshot()` identically

### SC-050-02 Storage stats report git object metrics, DB size, and cache telemetry
Given a seeded or active world
When  I `GET /api/storage/stats`
Then  it returns git object counts/bytes, working-tree bytes, SQLite DB bytes, blob bytes, and cache hit/miss counters

### SC-050-03 HEAD-keyed query cache serves repeated searches and invalidates on write
Given an active world
When  I search the same query twice without writing
Then  the second search records a cache hit and matches the first result
And   when a new sighting is recorded, the next search sees a cache miss and reflects the updated location immediately

### SC-050-04 Hot items rank frequently used, moved, pinned, and queried items
Given items with differing numbers of uses, sightings, pins, and lookups
When  I `GET /api/items/hot`
Then  the most active and queried items appear first with their current location and activity reasons

### SC-050-05 Cache and storage stats never write files into data/ on read
Given a world with `lastseen.db` closed or read-only inspection
When  queries, hot-item lookups, and `export_archive` run
Then  no extra cache files are created inside `data/`
