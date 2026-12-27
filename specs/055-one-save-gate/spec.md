# 055: One path for every save

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-27
**Depends on:** 003 (git first), 040 (locks and recovery), 046 and 052 (the other programs that save)
**Decisions:** ADR-0027. The first change in the [design note](../../diagrams/design-note.md#the-changes-in-order)

## Why
The dashboard, an assistant (`lastseen mcp`) and the command line are separate programs on one data folder. Each read first and
took the shared lock only to commit. So when two saved at the same moment, the second wrote back what it had read before the first:
a room disappeared, or a thing went back to its old place. Some saves also marked SQLite as up to date over a commit it never got.

## What you get
- **No change is lost**, whichever program saves. The second waits a moment, then sees what the first one did.
- **A program that dies halfway harms nobody.** What it hadn't committed is set aside in `data/recovered/` before the next
  save by any program, not only at the next start.
- **A stuck program can't block you for good.** After 30 seconds the save says another program is still saving, and nothing
  was changed.

Nothing to set up, nothing new on screen. The API gains one error: 503 `{"error": "busy", "detail"}`.

## Scenarios

### SC-055-01 Two programs saving at once keep both changes
Given one program has read what it's about to change and hasn't saved yet
When  another program saves a change to the same file (a second room, a thing's note, its place, the plan)
Then  both changes are there

### SC-055-02 Many programs at once lose nothing, and do nothing twice
Given several programs saving to the same few files as fast as they can
Then  every save is there, `rebuild()` equals `snapshot()` and the world repo is clean
And   the same undo, the same journal, or the first start on an empty folder from two programs lands once

### SC-055-03 SQLite never skips a commit
Given a commit that reached git and not SQLite, made by another program that stopped or by hand
When  any save runs (a use, a wash, an undo, giving up a search too)
Then  SQLite has that commit as well, even when it landed in the middle of the save

### SC-055-04 A save cut off partway
Given a program killed after writing files, in the middle of a line, while git runs, after the commit, or halfway through SQLite
When  another program that was open all along saves next
Then  a save that was committed is there whole, one that wasn't left nothing behind and has a copy in `data/recovered/`
And   git's own leftover lock is cleared, but never one that was there before that save, or that came after a save that only failed

### SC-055-05 Waiting has a limit, and everyone gets a turn
Given a program that holds the shared lock and doesn't let go
Then  every save waiting for it gives up after the limit with `busy`, nothing changed, and what it asked for can be tried again
And   reading goes on: after 5 seconds a read answers with what it knew before
And   when the holder is killed, the waiting save goes through
And   a program that saves many times in a row lets others in between

### SC-055-06 A save can't go round the gate
Given code that commits to the world repo without the gate, or on another thread
Then  it's refused before anything is written

### SC-055-07 The dashboard, an assistant and the command line together
Given `lastseen serve`, `lastseen mcp` and `lastseen journal --apply` on one folder, all saving at once
Then  every change from each of them is there, and each shows the others' right away
