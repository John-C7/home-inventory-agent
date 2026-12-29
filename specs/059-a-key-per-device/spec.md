# 059: A key per device, and who did it

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-29
**Depends on:** 013 (`By:`), 054 (pairing)
**Decisions:** ADR-0031, on top of ADR-0026. Change 5 of the [design note](../../diagrams/design-note.md#the-changes-in-order)

## Why
Pairing (054) gave each phone its own key, but "who did it" was still whatever the caller said, the API token could change
backup settings from anywhere, and a phone app has no good place for a cookie. The git remote's address, which can hold a password,
was shown to every paired phone.

## What you get
- **A change from a phone is signed with the name you gave that phone,** and nothing it sends can change that. Rename it under
  **Your phone** on the computer.
- **The computer's own controls answer only on the computer,** to the API token as well: backup, clean-up, reminders, devices.
- **A phone app can pair too.** It sends `"app": true`, gets its key in the answer instead of a cookie, and sends it as
  `Authorization: Bearer <key>`.
- **A password in the backup address is never shown again,** and saving the form without retyping it keeps it.

`PATCH /api/devices/{id} {name}` renames a phone, on this computer only.

## Scenarios

### SC-059-01 The key says who did it
Given two paired phones
When  each changes something, one of them claiming another name in `X-Lastseen-Actor` or a Tailscale header
Then  each commit's `By:` is the name of the phone whose key was sent
And   on this computer it's still the name the dashboard was given

### SC-059-02 Names tell phones apart
Given a phone paired under a name another one has
Then  it becomes "Pixel 2", a name with a line break or an emoji is tidied, and a rename shows up on its next change

### SC-059-03 The phone app keeps its own key
When  an app pairs
Then  the key is in the answer and no cookie is set, it works as a header, pairing again with it replaces the old one, and removing the
      phone stops it at once
And   a write by header still needs `X-Lastseen`

### SC-059-04 The API token can't reach the computer's controls
Given a request from another device with the API token
Then  reading and logging work, signed "API token", and everything that belongs to the computer is 403 `computer_only`

### SC-059-05 A sign-in in the backup address stays on the computer
Given a git remote whose address holds a password or a token
Then  no answer, no job and no terminal line shows it, and saving the form with the hidden part keeps the real one
