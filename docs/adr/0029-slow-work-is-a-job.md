# ADR-0029: Slow work is a job, done one at a time by a worker inside the server

**Status:** accepted   **Date:** 2026-12-29   **Spec:** 057

## Context
A push held the server's lock with no time limit, so a remote that didn't answer stopped every save. Packing ran inside every 250th
save. Reminders had a timer thread of their own, and nothing tried a failed push again or remembered that it failed.

## Options
1. **A queue service** (Redis, Celery). Built for this, but it's another program to install and look after for one home.
2. **The operating system's scheduler** (cron, Task Scheduler). Runs without lastseen, but it's set up differently everywhere, and a
   button in Settings still needs something inside the server.
3. **One worker thread in the API server, with its list on disk.**

## Decision
Option 3, `jobs.py`.
- Jobs run one at a time, held to it across programs by `data/.jobs.lock`. So a clean-up or a squash can't take files from a backup.
- The clock asks for work (packing after 250 changes, nightly work from 3:00, reminders by their interval). A night the computer was
  off is made up for at the next start. Its failures are tried again after 5, 30 and 120 minutes. A button's failure goes to you.
- A button waits up to 20 seconds, then gets `202 {"job": …}` and the job goes on.
- Time limits are kept by `proc.py`: git runs in its own process group and is stopped together with what it started.
- **Packing takes no save lock.** The design had it hold the shared lock at a quiet moment. git is made to pack while others write, as
  long as unused objects are kept (`repack -A`, where it was `-a`): one of them may be what a save is about to use.
- **Squashing does hold the save gate**, because it deletes the old history. The branch now moves in one `update-ref`. Before, git was
  on a branch with no commits for a moment, and a crash there would have started an empty world on the next run.
- A push names the exact commit it sends. If the remote holds a history that isn't ours any more, it goes to a new branch.

## Consequences
- Without the server running nothing happens by itself. `lastseen compact`, `sync push` and the rest do the same work in a terminal.
- The time limit covers git and the network. Work in Python isn't cut off, so it has to be short or check the time itself.
- A squash of a large history can keep saves waiting. After 30 seconds they say so, and nothing is lost.

## Revisit when
Two jobs really need to run at once, or lastseen runs without its server for days.
