# 058: Plan

1. **`crypt.py`**: the recovery key, sealing with it, and the passphrase bundle. The old bundle format can only be opened.
2. **`backup.py`**: `take_snapshot` and `put_back` come out of export and restore, so the nightly backup proves itself the same way.
3. **`nightly.py`**: the folder, what's new, what's kept, the settings that go along, the weekly test.
4. **Jobs** `backup` and `test`, due at night (057). `lastseen backup` and `lastseen restore <folder>` in a terminal.
5. **Settings:** Nightly backup, and a warning on every page when it needs you.

## Deviations
- The backup job isn't told to the reminders webhook. The warning is on the dashboard only.
- `items.csv` isn't in it: nobody can open it there without restoring.
