# 054: lastseen as an app on your phone

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-27
**Depends on:** 026 (part B, which this builds), 037 (labels and their address), 040 (the local guard), 053 (closet photos)
**Decisions:** ADR-0026 (pairing), ADR-0010 (a web app over your own network, no native app)

## Why
The pages have fitted a phone since 031, but the phone couldn't be let in safely: over a tailnet, any device could read and
change your home, and setting a token locked the phone's own pages out. It also had no real icon, no camera button, and a
browser error when the computer was asleep.

## What you get
**Your phone** (`#/phone`, under More): the steps from nothing to an icon on your home screen. Tailscale on both, one command,
one address, then **Show a code**. Scan it with the phone's camera, give the phone a name, and it's in. The page lists your
phones and removes one at once.

- **The server still listens on 127.0.0.1 only.** `tailscale serve` hands your own devices' requests to it. Nothing here opens a port.
- **Every other device needs pairing**, whatever it asks for. Only the app's own empty page, `GET /api/health` and pairing answer without it.
- **A few things stay on the computer**: adding or removing phones, storage clean-up, backup sync, reminder settings, the
  labels' address, and starting over. The phone says so.
- **It installs**: an icon, its own window, and the last page shell kept so it opens at once. With the computer off it says
  so plainly. No inventory, photo or answer is ever stored on the phone by the app's cache.
- **The camera**: on a touch screen, **Take a photo** sits in Log, Items, Add an item, a thing's page and the closet, next to
  choosing a picture. Photographing something new opens Add with the photo already in. Clothes are cut out for the closet.

## API
| Call | What |
|---|---|
| `GET /api/devices` | this computer only: `{devices: [{id, name, paired_at, last_used}], address, reach}` |
| `POST /api/devices/code` | this computer only: 201 `{code, link, expires_in}`. A new code replaces the last one |
| `POST /api/devices/pair` `{code, name}` | from the phone: 201 `{id, name}` and the phone's key in an HttpOnly, SameSite=Strict cookie. 403 `bad_code` |
| `DELETE /api/devices/{id}` | this computer only: 204, and that phone's next request is refused |

Unpaired: 401 `not_paired`. From a phone, for something the computer keeps: 403 `computer_only`.

## Scenarios

### SC-054-01 A device that isn't paired gets nothing
Given a request by another allowed name, or passed on by a proxy even under the name 127.0.0.1
Then  every `/api/` call but health and pairing is 401 `not_paired`, photos included, and health doesn't say where the data is

### SC-054-02 A code pairs one phone, once
Then  the code gives a key in an HttpOnly, SameSite=Strict cookie (Secure over https), reads and writes work with it, and the same code is refused the second time

### SC-054-03 A code can't be guessed or kept
Then  it dies after 10 minutes and after 5 wrong tries, and a new code replaces the old one

### SC-054-04 Removing a phone works at once
Then  its next request is 401, others still work, and pairing the same phone again doesn't list it twice

### SC-054-05 The key is never stored
Then  `data/config/devices.json` holds a hash, not the key; it survives a restart, and is in neither git nor a backup

### SC-054-06 Phones can't do what belongs to the computer
Then  adding or removing phones, storage clean-up, sync, reminder settings, the labels' address and starting over are 403 `computer_only`

### SC-054-07 A paired phone still passes the old guard
Then  a write without `X-Lastseen`, from another origin, or by a name that isn't allowed is refused as before, and the API token still works for agents

### SC-054-08 It can be installed
Then  the manifest names a 192 and a 512 px PNG icon and a maskable one, each the size it says, and the page and the worker are never cached by the browser

### SC-054-09 The worker keeps the shell and nothing else
Then  pages come from the computer first and the kept shell second, hashed files from the cache first, and anything under `/api/` is never touched

### SC-054-10 The code in a link is read back
Then  `#/pair/K7QM-4TXP`, lower case, spaces and a missing dash all give the same code, and anything else gives none

### SC-054-11 Pair, photograph and add in the browser (manual)
Run by `web/e2e/phone.spec.ts`, reached under another name than 127.0.0.1.
Unpaired shows the pairing screen; the code lets it in; a photo becomes a thing with a place; with the server out of reach the app still opens and says so; removing the phone locks it out

### SC-054-12 On your own phone (manual)
Tailscale on both, scan, install from Chrome's menu, photograph a thing, scan a printed label

## Non-goals
- Logging while the computer is off. An outbox that replays later is the next step (026).
- A native app, notifications, and running models on the phone.
- Accounts for other people (013).
