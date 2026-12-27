# 055: Plan

1. **The gate** (`savegate.py`): `World.saving()` takes the program's lock, then the shared one, sets aside a cut-off save, catches up
   with git, and keeps SQLite in one transaction until the end. `@saves` puts a whole method inside it.
2. **Every method that saves** gets `@saves`, and loses its own locking. `WorldRepo.transaction` refuses a save without the gate.
3. **Cut-off saves** (`worldrepo.py`): `.git/lastseen.saving` is there from a save's first write to its commit. Checking for it costs
   one look, so it's done before every save.
4. **The lock**: a time limit on every system, and a second lock file (the turn) so nobody waits behind a program that saves nonstop.
5. **Tests** with real programs (`tests/save_worker.py`), also run on Windows in CI, where locks work differently.

## Deviations
- The design's op id ("was this saved already?") is change 6, with the phone's outbox. Nothing sends one yet.
- Packing after every 250th save still runs inside the gate, and "Compact" still pushes under the program's lock: that's change 3.
- A journal is one save per line, not one for the whole file, so a long import doesn't keep the dashboard waiting.
