# 064: The phone app on its own

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-31
**Depends on:** 061 (the phone app), 062 (the catalog), 063 (the new look)
**Decisions:** ADR-0035

## Why
The phone app (061) had to be paired with a computer before it did anything, kept the whole home as one value that was written again
with every change, had no pictures, and only ran while `npx expo start` ran on the computer. It should work by itself, without the
internet, and feel instant.

## What you get
- **Start on this phone**: pick your rooms and go. No computer, no account, no network. Everything is kept on the phone.
- **Join a computer later**: pair as before, and all you did goes along, in order and once. A room that's already there isn't made twice.
- **Tabs**: Find, Catalog (wardrobe, shoe rack, desk), Places, This phone. A picture for every thing, in the look of 063.
- **Photos**: take or choose one, also offline. It's shown at once, uploaded when the computer is there, and cut out there.
- **Pictures are on the phone** after the first sync, so the catalog is whole without a network.
- **New places, and removing a thing**, on the phone.
- **An app you install**: the "Android app" workflow builds `lastseen.apk`. It needs neither Expo Go nor the computer to run.

## How it's kept
Small rows in SQLite: one per thing, one per change that waits, one for each list. A change writes only the rows that differ, in one
transaction, so the copy and the outbox can't disagree after a crash. A row that can't be read is set aside and fetched again.

## API
| Call | What changed |
|---|---|
| `GET /api/changes` | gains `shape`, a number that goes up when things gain a field. A copy with another shape asks for everything once |
| `POST /api/setup/places`, `POST /api/closet/digitise` | now part of what a phone may count on (`docs/api/phone-v1.json`) |

`mobile/src/core/start.json` holds the categories a home begins with. `python -m lastseen.phone_api` writes it together with the API's file.

## Not yet
Removing a place (Undo does it right after). Outfits, laundry, packing lists, routines, lending and reminders are still on the computer only. A home that's only on the phone has no
backup: the app says so.

## Scenarios

### SC-064-01 A home begins on the phone
Given no computer and no network
Then  choosing rooms is enough to begin, and nothing is sent anywhere

### SC-064-02 Everything works without a computer
Then  things and places can be added, moved, edited, undone and removed, and are there after the app was closed

### SC-064-03 Joining a computer sends all of it, once
Given a home on the phone and a home on the computer that share a room
When  they're paired, and answers get lost on the way
Then  everything arrives, nothing twice, and the shared room stays one

### SC-064-04 A change writes little, and all or nothing
Then  a move writes at most two rows, a failed write changes nothing, and a broken row is fetched again

### SC-064-05 A photo can wait
Given a photo taken offline
Then  it's shown at once, arrives later with its cut-out, and Undo gives the old one back; one that can't be used is told and holds nothing up

### SC-064-06 Pictures are there without the computer
Then  each is fetched once, shown from the phone, and forgotten when no thing has it any more

### SC-064-07 A computer that tells more is asked for everything once

### SC-064-08 The drawings, colours and kinds are the dashboard's

### SC-064-09 What the first version of the app kept is taken over

### SC-064-10 The installed app works in aeroplane mode (manual)
Then  on an Android emulator without a network it begins a home, keeps a thing over a restart and shows it in the catalog
      (`mobile/e2e/android.py`, run by the "Android app" workflow)

### SC-064-11 A copy without its key
Given a phone that was restored from a backup, so its key is gone
Then  it asks to be paired again, and doesn't call the copy a home that only exists here

### SC-064-12 What goes wrong takes nothing along
Then  a row that can't be read, a refused place, or a picture the computer chokes on costs nothing else of what you did
