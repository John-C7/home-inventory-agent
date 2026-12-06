# ADR-0004: One SQLite connection per thread, WAL mode

**Status:** accepted · **Date:** 2026-10-01

## Context
FastAPI runs sync endpoints in a thread pool. Iteration 1 shared one `sqlite3` connection (`check_same_thread=False`) and only locked writes. When iteration 2's pages started firing 5–9 requests at once, reads on the shared connection interfered: `/api/items` intermittently returned a row whose `doc` column was `None`, which surfaced as a 500.

## Options
1. Lock every read as well as every write. Simple, but it serialises all requests.
2. **One connection per thread (`threading.local`), with WAL journal mode.** Readers never block the writer, and writes stay serialised by the existing lock.
3. Make every endpoint `async`, running on one event-loop thread. It's a big change, and blocking git calls would then stall everything.

## Decision
Option 2: `Store.conn` is a property that opens a connection per thread, and `PRAGMA journal_mode=WAL` is set once. The test `test_concurrent_reads_do_not_interfere` fires 36 requests from 12 threads.

## Consequences
- `lastseen.db-wal` and `-shm` files appear next to the database. They're covered by `data/` in `.gitignore`, and `make reset-data` removes `lastseen.db*`.
- A handful of idle connections per worker thread, which doesn't matter for one household.

## Revisit when
There are multiple processes (for example, a separate perception worker writing the projection). Then use Postgres, or one writer process.
