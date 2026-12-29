# ADR-0020: Git packfile compaction + commit-graph and HEAD-keyed hot state/query cache

**Status:** accepted (packing itself changed by ADR-0029: `repack -A`, as a job, without the save lock)   **Date:** 2026-12-05

## Context
Every write in `lastseen` appends JSONL log lines and rewrites item YAML files in `data/world`, creating loose git objects (each a separate file on disk, minimum 1 filesystem block per object) and growing history lookups over time. Meanwhile, repeated reads (`summary()`, `search()`, `organise()`, `item_detail()`) re-query SQLite and re-score items even when `HEAD` has not changed.

## Options
1. **Rewrite or squash git history:** Shrinks `.git`, but breaks append-only commit hashes, blob references, and item version history (`SC-003-05`, `ADR-0002`, `ADR-0013`).
2. **Lossless git packfile compaction + commit-graph (`git repack -a -d` + `git commit-graph write --changed-paths`) + in-memory HEAD-keyed multi-tier cache:** Keeps every commit, tree, blob, and SHA-1 unchanged while delta-compressing repetitive YAML/JSONL revisions into one packfile, accelerating `git log -- items/<id>.yaml` with changed-path bloom filters, and serving hot current state, hot items, and recent search queries from an in-memory cache invalidated whenever `HEAD` changes.

## Decision
Option 2.
- `WorldRepo.compact()` runs `pack-refs --all`, `repack -a -d -q --depth=50 --window=50`, and `commit-graph write --reachable --changed-paths` under `WorldRepo._lock`. `HEAD` and `Store.snapshot()` are guaranteed invariant.
- `WorldCache` lives strictly in memory (never writes files into `data/` on read, preserving `SC-035-09`). Its state tier is keyed by `head_sha`, and its bounded LRU query tier is keyed by `(head_sha, time_bucket_10s, query, limit)` with LFU item-access and query counters powering `World.hot_items()`.

## Consequences
- Disk usage per hundred commits drops sharply by delta-compressing small `items/*.yaml` and `YYYY/MM/DD.jsonl` blobs into one packfile without losing a single commit or blob SHA.
- Repeated search, tree, and evidence reads skip SQLite/scoring while `HEAD` is unchanged, and any commit immediately invalidates stale entries.

## Revisit when
Multi-writer concurrent processes require a shared cache (e.g., Redis) or history exceeds ~500k commits requiring split packfiles / midx.
