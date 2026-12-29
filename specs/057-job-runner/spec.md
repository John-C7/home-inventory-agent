# 057: Slow work, away from saving

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-29
**Depends on:** 050 (packing), 055 (the save gate), 056 (settings files)
**Decisions:** ADR-0029. Change 3 of the [design note](../../diagrams/design-note.md#the-changes-in-order)

## Why
A push to the backup remote held the server's lock and had no time limit, so a remote that didn't answer stopped every save. Packing
ran inside every 250th save. After "Bundle & squash history" the remote refused every later push.

## What you get
- **Saving never waits for the network or for packing.**
- **One slow job at a time,** each with a time limit. A clean-up can't pull files away from a backup.
- **The push runs by itself every night,** if you tick the box, and is tried again when it fails.
- **Settings shows how each job went last,** and `lastseen jobs` does in a terminal.

`GET /api/storage/jobs` lists them. A button's job that takes longer than 20 seconds answers `202 {"job": …}` and goes on.

## Scenarios

### SC-057-01 A slow push blocks nobody
Given a push to a remote that takes its time
When  you save something
Then  the save is done before the push is

### SC-057-02 A job that hangs is stopped
Given a push that never ends
Then  it's stopped at its time limit, with the programs git started, and the job says why
And   closing lastseen stops it too

### SC-057-03 Saves go on while the history is packed
Given several saves landing while git packs
Then  they don't wait, nothing is lost, `git fsck` finds nothing wrong, and `rebuild()` equals `snapshot()`
And   packing starts by itself after 250 changes, from any program, and never inside a save

### SC-057-04 One job at a time
Given a job running in one program
When  another program starts one
Then  it waits its turn, or says that another one is running

### SC-057-05 Jobs survive a restart
Given a job that waits, and one that was running when lastseen stopped
When  lastseen starts again
Then  both are done, but squashing the history is never started again by itself

### SC-057-06 A failed job is tried again, or told
Given a push that fails
Then  one that ran by itself is tried again later, and one you pressed tells you right away
And   no password in a remote's address shows up in what it says

### SC-057-07 Nightly work catches up
Given a night the computer was off
Then  the push is due at the next start, and not again until the next night

### SC-057-08 A squashed history can still be pushed
Given a history that was pushed and then squashed
When  it's pushed again
Then  it goes to a new branch, the old one stays as it was, and later pushes use the new one
And   the old history is really gone from this computer afterwards, except in the bundle

### SC-057-09 Squashing is one step
Given a program killed while it squashes the history
Then  the history is the old one or the new one, with every file as it was

### SC-057-10 A long job doesn't keep the page waiting
Given a job that's still going after the time a button waits
Then  the answer is 202 with the job, and the list shows it running and then how it went

### SC-057-11 Settings shows the jobs (manual)
Settings has "Background work": each job, how it last went and when, what runs and what waits. Works at 375 px, light and dark.
