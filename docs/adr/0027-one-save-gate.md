# ADR-0027: Every save goes through one gate that locks before it reads

**Status:** accepted   **Date:** 2026-12-27   **Spec:** 055

## Context
Three programs write to one data folder: the API server, the MCP server and the command line. A lock file already kept their commits
apart, but it was taken for the commit only. What a save had read and checked could be out of date by then, so it wrote another
program's change away. Each feature also had to remember to catch SQLite up first, and four didn't. ADR-0011 said that recovery on
start isn't enough once several programs write.

## Options
1. **One program that writes, and the others ask it.** No shared lock at all, but the assistant and the command line stop working
   when the dashboard isn't running, and it needs a protocol between them.
2. **Check at the commit and try again** (optimistic). Nobody waits, but every save has to be written so it can run twice.
3. **Take the lock before reading**, in one place that every save goes through.

## Decision
Option 3, `World.saving()`.
- The order is always this program's lock, then the shared one. Then it sets aside a cut-off save and catches up. Only then does the
  save read, check and commit, and SQLite gets all of it in one transaction.
- `@saves` marks a method that saves. The world repo refuses a commit from outside the gate, so a new feature can't forget it.
- A mark in `.git/` says a save is under way. Found by whoever has the lock, it means the save was cut off (the operating system
  releases a dead program's lock), and ADR-0011's recovery runs right then.
- The lock is the operating system's own (`flock`, or `msvcrt.locking` on Windows), tried again every 10 ms for 30 seconds. Trying
  again isn't fair by itself, so a waiting program first takes the turn, a second lock file that the last one has to queue for too.

## Consequences
- Two saves never overlap. One takes about 0.15 s, so at home the wait isn't noticed.
- Nothing slow may go inside the gate. Packing still does, every 250 saves (change 3 in the design note).
- git run by hand takes no lock of ours. A commit it makes in the middle of a save is noticed, and SQLite is rebuilt.
- On Windows a git that outlives its killed program doesn't keep the lock, as it does elsewhere. The next save waits up to 5 seconds
  for git's own lock files to go, then clears the ones that save left.
- After a program is killed mid-save, git run by hand before the next save looks like that save's leftovers: its lock can be cleared
  and an uncommitted edit set aside in `data/recovered/`.
- A data folder on a network drive or a synced folder isn't covered: those locks can't be trusted there.

## Revisit when
Saves take longer than a second, or a phone saves without the computer (change 6 brings the op id that makes a retry safe).
