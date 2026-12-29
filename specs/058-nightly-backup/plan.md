# 058: Plan

1. **`crypt.py`**: the recovery key, sealing with it, and the passphrase bundle. The old bundle format can only be opened.
2. **`backup.py`**: `take_snapshot` and `put_back` come out of export and restore, so the nightly backup proves itself the same way.
3. **`nightly.py`**: the folder, what's new, what's kept, the settings that go along, the weekly test.
4. **Jobs** `backup` and `test`, due at night (057). `lastseen backup` and `lastseen restore <folder>` in a terminal.
5. **Settings:** Nightly backup, and a warning on every page when it needs you.

## Deviations
- The backup job isn't told to the reminders webhook. The warning is on the dashboard only.
- `items.csv` isn't in it: nobody can open it there without restoring.

## After a separate review (2026-12-29)
- Backups are ordered by number. In the order of their times, a clock that jumped could hide or delete the newest one.
- A backup that never runs is a problem too, not only one that fails.
- A drive pulled out halfway, a part of it that can't be read, and a full one each do the right thing.
- Only damage that a test found makes the next backup write everything again.
- Histories set aside by a squash are backed up.
- A small backup made today is in the tests, so a later version that couldn't restore it would be noticed.
