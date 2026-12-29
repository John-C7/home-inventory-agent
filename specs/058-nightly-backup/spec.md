# 058: A nightly encrypted backup that tests itself

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-29
**Depends on:** 035 (export and restore), 057 (jobs)
**Decisions:** ADR-0030. Change 4 of the [design note](../../diagrams/design-note.md#the-changes-in-order)

## Why
Photos were only in a backup you started yourself, and the git remote holds the history alone. A dead disk could cost you months.

## What you get
- **Choose a folder once:** a USB drive, a disk at home, or a folder that a cloud app syncs. From then on lastseen backs up every night
  the computer is on, or at the next start.
- **Everything is in it:** the whole history (what a squash set aside too), every photo in use, reminder choices and the label address. Nobody can read it without
  your **recovery key**, which is shown once.
- **Once a week it restores the newest backup** into a temporary folder and counts. Settings tells you when that fails, or when there
  has been no backup for 3 days.
- **It stays small:** a photo is copied once, and backups are kept for 7 days, 5 weeks and 12 months.
- **To restore on any computer:** `lastseen restore <folder> --into <new folder>`, and type the key.

Left out on purpose, because they can hold secrets: the webhook address, the git remote's address and paired phones.

API: `GET/PUT/DELETE /api/backup`, `POST /api/backup/run`, `/test` and `/check-key`. Changing any of it works only on the computer.

## Scenarios

### SC-058-01 A backup brings everything back
Given a home with photos, reminder choices and a label address
When  it's backed up and restored on another computer with only the folder and the key
Then  the commit, every count, every photo and those settings are the same
And   a backup made by the first version of this still restores
And   the webhook, the git remote, the phones and the recovery key aren't in it

### SC-058-02 Nobody reads it without the key
Given the backup's folder
Then  no name of a thing, photo hash or picture can be found in it
And   another key, a mistyped key, a changed file or two swapped files are refused with a sentence, and nothing is restored

### SC-058-03 Only what's new is copied
Given a backup from yesterday
When  one photo was added since
Then  only that photo is copied, and with nothing changed no new backup is made

### SC-058-04 A backup that was cut off doesn't count
Given a backup stopped at any point
Then  the one before it still restores, and the next one is whole

### SC-058-05 The weekly test finds damage, and the next backup repairs it
Given a photo or a history in the folder that got damaged
When  the weekly test runs
Then  it fails and Settings says so, and the next backup writes what was damaged again

### SC-058-06 The drive isn't plugged in
Given a backup folder that isn't there
Then  the job fails with a sentence that says so, nothing is written anywhere else, and it's tried again
And   the same when it's pulled out halfway
And   after 3 days without a backup, or 3 weeks without a test, Settings shows a problem, also when no job ever failed

### SC-058-07 Old backups go, and nothing still needed does
Given backups from many months
Then  the newest of each of the last 7 days, 5 weeks and 12 months stay, and so do the photos they refer to
And   the last one made is always the newest, whatever the clock said, and a file of yours in the folder stays

### SC-058-08 The key is shown once
When  I turn the backup on
Then  the answer holds the key, and no later answer does
And   I can check the copy I kept, and a new key starts a new folder without touching the old one

### SC-058-09 A photo that's already lost doesn't stop the rest
Given a photo missing or damaged on this computer
Then  everything else is backed up, and the job says how many photos it couldn't back up

### SC-058-10 Saving goes on during a backup
Given a backup under way
When  I save something
Then  the save doesn't wait, and the backup is the home as it was when it began

### SC-058-11 The bundle you download uses the same library
Given a passphrase bundle made by an older lastseen
Then  it still opens, and new ones are made with the `cryptography` library

### SC-058-12 Settings (manual)
"Nightly backup" has the folder, the last backup and test, "Back up now", "Test it now" and "Check my key". Turning it on shows the key
there, with Copy, until I press "I've put it somewhere safe". A problem shows as a warning on every page of the computer's dashboard.
Works at 375 px, light and dark.
