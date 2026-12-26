# 037: QR labels for boxes and places

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-26
**Depends on:** 051 (containers), 023 (place pages), 026 (reaching lastseen from a phone), 039 (print styles)

## Why
A closed box says nothing about what's in it. lastseen knows, but you'd have to remember what you called the box.

## What you get
**Labels.** Tick boxes and places, pick a sticker sheet, print. Point your phone's camera at a sticker and that box's page
opens: what's in it, and where it goes. A box's page and a place's page each have **Print a QR label**.

- Three A4 sheets: 8 big, 21 medium or 65 small labels, in the layouts sticker makers use. Start at the first label that's left.
- The codes are made in the browser by lastseen itself. Nothing is sent anywhere, and there's no library.
- A label holds an address and an id, nothing else: no list of contents, no place, no home address. Renaming or moving the
  box doesn't make its label wrong.
- The address has to be one your phone can open. lastseen uses the one you opened the page at, unless that's this computer
  only (127.0.0.1); then it asks. It says so when a phone couldn't open it.

## API
| Call | What |
|---|---|
| `GET /api/labels/base` | `{base, reach}`: the saved address, and `ok`, `loopback` (only this computer) or `not_allowed` (not in `LASTSEEN_ALLOWED_HOSTS`) |
| `PUT /api/labels/base {base}` | saves it; empty clears it. 422 unless it's http(s) with a host and nothing after it. Kept in `data/config/labels.json`: no commit |
| `#/places/<id>`, `#/item/<id>` | what the codes open. `#/place/<id>` still works |

## Scenarios

### SC-037-01 The codes follow the standard
Then  error correction, format, version, alignment and capacity match the published values of ISO/IEC 18004

### SC-037-02 A code reads back as what went in
Given text of every length up to the largest size, each of the eight masks, and other alphabets
Then  reading the squares back gives the same text, and text that's too long is refused

### SC-037-03 Labels fit their stickers
Then  every label of every sheet is on the page without overlap, a start at label 20 leaves 19 free, and the rest goes to a new sheet

### SC-037-04 A label opens the right page
Then  a place's code is `<address>/#/places/<id>`, a container's `<address>/#/item/<id>`, never 127.0.0.1 unless you typed it

### SC-037-05 The address is a setting of this computer
When  it's saved, changed and cleared
Then  no commit is written, `reach` says whether a phone can open it, and a write without the app's header is refused

### SC-037-06 Only an address
Then  another scheme, a sign-in, a path, a query or a space is 422, and a broken file counts as no address

### SC-037-07 Pick, print and scan (manual)
Covered by Playwright in `web/e2e/labels.spec.ts` up to the paper; scanning a printed sheet is done by hand.
