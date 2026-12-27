# ADR-0028: Photos and settings are written beside their place and moved over it

**Status:** accepted   **Date:** 2026-12-27   **Spec:** 056

## Context
Photos and settings aren't in git, so a bad write can't be taken back. A photo was written straight to its final name, and an
upload of the same photo saw a file there and left it. Clean-up removed anything nothing referred to yet. Reminder and backup
settings were read, changed and written back with no lock, sometimes with the network in between.

## Options
1. **Send these through the save gate.** One lock, but a photo upload or a reminder would wait behind every save, and the gate
   allows no picture work or network.
2. **Move settings into SQLite.** It has transactions, but SQLite here is a copy that can be deleted and rebuilt from git.
3. **Write then move, and two small locks of their own.**

## Decision
Option 3, `safefile.py`.
- A file is written under its own temporary name, synced, and moved over the old one.
- `data/config/.settings.lock` is held from reading a settings file to writing it. Nothing slow is inside: what a send or a push
  learnt is added to the settings as they are by then, not as they were before it.
- `data/.photos.lock` is held while a photo is written or removed. Clean-up leaves photos younger than a day, and uploading
  one again counts as new. A file that doesn't match what's uploaded is replaced.
- A settings file that can't be read is never replaced by defaults: the change fails, and a file that isn't settings any more
  is kept beside its place as `<name>.broken-<time>`.
- `devices.json` is read again before every change and when it has changed on disk, so a removal holds in every server.
- Windows won't move a file that another program has open, so the move is tried again for up to 5 seconds.

## Consequences
- A deleted-by-mistake window of one day is gone, at the price of clean-up freeing space a day later.
- A cut-off photo is repaired only when that photo is uploaded again. Nothing looks for broken ones by itself.
- A photo saved to nothing for over a day can still be cleaned up.
- The locks are the operating system's, so a data folder on a network or synced drive isn't covered (as ADR-0027).

## Revisit when
Settings grow past a handful of small files, or the nightly backup (change 4) needs a steady set of them.
