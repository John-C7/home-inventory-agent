# ADR-0011: Recover an interrupted save by setting it aside, not by committing it

**Status:** accepted · **Date:** 2026-10-01

## Context
A write is: write the files, then `git commit -- <paths>`, then update SQLite. If the process stops
between the first two steps (a crash, a killed terminal, a full disk), the working tree holds
changes that no commit describes. `Transaction.rollback()` only runs when Python sees an exception,
so it can't help after a hard stop. The next write to the same day's JSONL file, or the same item
file, would commit the stray lines too, under a message that doesn't mention them (B-06, spec 040).

## Options
1. **Commit the leftovers on start** ("recover: …"). It keeps everything, but it records a change the
   user never confirmed and that may be half-written (a truncated YAML file).
2. **Reset to HEAD and drop the leftovers.** Clean, but it deletes data without a trace.
3. **Copy the leftovers out of the world repo, then reset to HEAD.** On start, every dirty world path
   (`git status --porcelain -z --untracked-files=all` over the world's own paths) is copied to
   `data/recovered/<time>/` with a README listing them, and only those paths are reset
   (`git reset -- <paths>`, `git checkout HEAD -- <paths>`), plus `git clean` over the world's directories.
   A tracked file outside the world's own paths keeps any uncommitted edit.

## Decision
Option 3. The world repo only ever holds what a commit says, and nothing is lost: the stray files
sit next to the data directory, outside git, where the owner can look at them. The SQLite
projection never saw them (it is updated after the commit), so nothing else needs undoing.

## Consequences
- A warning is logged on the start that recovers anything; a clean tree costs one `git status`.
- `data/recovered/` is never read by lastseen. It grows only when a save was interrupted.
- `rebuild()` still reads the working tree; after recovery the tree *is* HEAD, so that is safe.

## Revisit when
- Writes become multi-process (two servers on one data directory): start-up recovery could then reset
  another process's in-flight write, and a lock file would be needed first.
- `rebuild()` moves to reading HEAD directly (`ls-tree` + `cat-file --batch`).
