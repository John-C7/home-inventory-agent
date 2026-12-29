# 057: Plan

1. **Time limits** (`proc.py`): every git started inside `time_limit` shares the time that's left, and is stopped with its children.
2. **Jobs** (`jobs.py`): the kinds of slow work, the list on disk, the worker, the clock. `do` is the same work without the worker.
3. **Take slow work out of the locks:** the push, the encrypted bundle and packing hold none; squashing is one step.
4. **`storage.py`**: the storage methods leave `service.py` for a mixin of their own (change 7: split `World` as it's touched).
5. **Settings:** Background work, and buttons that cope with "still going".

## Deviations
- The design packed at a quiet moment under the shared lock. It isn't needed: see ADR-0029.
- Asking for work from the command line does it there and then, in turn with the server's jobs, rather than leaving it for the server.
