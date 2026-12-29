# ADR-0030: The nightly backup is encrypted files in a folder you choose

**Status:** accepted   **Date:** 2026-12-29   **Spec:** 058

## Context
`lastseen export` (ADR-0016) makes a backup that proves itself, but only when you run it, unencrypted, and with every photo again each
time. ADR-0016 also keeps settings out of every archive, and said a later backup should reuse its manifest and restore drill.
Encryption in `sync.py` was put together by hand from standard parts.

## Options
1. **Upload to a cloud service's API.** Works away from home, but needs an account, a token and a client for each service.
2. **restic or borg.** Excellent at this, but another program to install and keep up to date, on Windows too.
3. **Encrypted files in a folder.** A USB drive, a disk at home and a cloud app's folder all look like one.

And for the encryption: `cryptography` (the usual library, with wheels for every system we run on) or `pyrage` (the age format, which the
`age` tool can open too, but far fewer people use the library).

## Decision
Option 3 with `cryptography`: AES-256-GCM, keys made from the recovery key with HKDF, and scrypt for the passphrase of the bundle you
download. No cipher of our own is left, except for reading bundles made before this.
- **The recovery key** is 160 random bits, shown once, with a check for typing mistakes. This computer keeps it, because it has to back
  up alone and your data lies there unencrypted anyway. Settings asks now and then whether you can still find your copy.
- **A photo is one file, written once,** named by a keyed hash, so the folder doesn't tell which photos you have. Its name is part of
  what's sealed, so files can't be swapped.
- **Backups are numbered.** Clocks jump, so the number says which one is newest and the time in the name is only for you.
- **The history is a whole git bundle each time,** sealed in pieces of 64 MB so that its size doesn't matter. It's small next to the photos, and any backup restores without the others.
- **The manifest is written last.** A backup without one was cut off and is removed.
- **The first half of an export and the second half of a restore are shared** (`backup.take_snapshot`, `backup.put_back`): both rebuild and
  count.
- **Some settings are in it,** which changes ADR-0016: reminder choices and the label address. Webhook, git remote, phones and the key
  itself aren't, because they can hold secrets. Archives from `lastseen export` stay as they were.
- **Only you make the folder, in Settings.** It gets a small sealed file, and every write looks for it first, so a missing USB drive, or one that's pulled out halfway, doesn't fill up this disk without a word.
- **A backup from another version** is held to its commit, its bundle and its photos. Its counts are compared only when the tables are the same.
- **After a test that found damage** the next backup looks inside every photo it has and writes the damaged ones again.
- A photo that's already lost here doesn't stop the rest. (An export still refuses: you're there to read why.)

## Consequences
- Lose the key and the computer, and the backups are gone. That's the point of the key, and the reason it's shown so loudly.
- Whoever can read this computer's files can read the key. They can also read the home itself.
- A test restore reads every photo back once a week. On a slow drive that takes a while, away from saving.
- A photo is sealed in memory, one at a time, and the history 64 MB at a time.

## Revisit when
Someone wants to back up without a folder.
