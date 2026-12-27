# 056: Safe photo and settings files

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-27
**Depends on:** 003 (photos), 037, 051, 054 (settings), 055 (the save gate)
**Decisions:** ADR-0028. Change 2 of the [design note](../../diagrams/design-note.md#the-changes-in-order)

## Why
Photos and settings live outside git, so git can't give them back. A photo cut off while being written stayed broken, even
when you uploaded it again. Clean-up could delete a photo you had uploaded and not saved yet. Two changes to a settings file
at once could lose one, and a snooze pressed while a reminder was being sent vanished.

## What you get
- **A cut-off write does no harm.** A file is the old one or the new one. A broken photo is repaired by uploading it again.
- **Clean-up leaves photos younger than a day.** Uploading a photo again makes it new.
- **No setting is lost** when two things change settings at once.
- **A big upload doesn't stall everyone else.**

## Scenarios

### SC-056-01 A photo cut off while being written is repaired
Given a photo file holding only part of its picture
When  the same photo is uploaded again
Then  the file is whole

### SC-056-02 A write that stops partway leaves the old file
Given a file that is about to be replaced
When  the write fails before it takes the file's place
Then  the old file is unchanged and no temporary file is left

### SC-056-03 Clean-up leaves new photos
Given photos that nothing refers to
When  clean-up runs
Then  only those older than a day go, and one uploaded again today stays

### SC-056-04 Programs changing settings at once keep every change
Given several programs snoozing different reminders at the same moment
Then  every snooze is there
And   a phone removed by one program stays removed in another

### SC-056-05 A snooze pressed while a reminder is being sent stays
Given a reminder is on its way to the webhook
When  you snooze something before it has been delivered
Then  the snooze is there afterwards, and so is the record of the delivery

### SC-056-06 A backup remote changed during a push stays changed
Given a push to the backup remote is running
When  you point the backup somewhere else
Then  the new place is kept

### SC-056-07 Picture work happens off the main thread
Given an upload of a photo, on its own or with an event
Then  the picture is shrunk off the thread that answers everyone

### SC-056-08 Settings that can't be read are never replaced by defaults
Given a settings file that another program holds, or that was saved with a mark at its start
When  you change a setting
Then  the settings already there are kept, or nothing is changed
And   a file that isn't settings any more is kept beside its place
