# 024: Google Maps Timeline: where you went becomes suggested events

**Repo:** lastseen   **Status:** planned (phase 6)   **Date:** 2026-10-01
**Depends on:** 021 (events, routines), 020 (commit index), 005 (locator)
**Decisions:** ADR-0009 (proposed)

## Why
You already carry a diary of where you went: Google Maps Timeline. "Gym 18:10–19:40", "Office 08:40–18:05" and "Tennis club, Saturday 10:00" are exactly the events of spec 021. Today you log them by hand or tap a routine. With Timeline, lastseen can **suggest** them for you to accept.

## What's possible (checked 1 Oct 2026)
- **There's no Timeline API.** Google's Data Portability API has Maps scopes, but none for Timeline or location history. https://developers.google.com/data-portability/user-guide/scopes
- **Timeline lives on the phone now.** Server-side history and the web Timeline are gone. Takeout no longer has a readable Timeline; the cloud "Backup" is encrypted and only restores to a device. https://support.google.com/maps/answer/6258979
- **How to export it yourself:**
  - **Android:** Settings → Location → Location services → Timeline → **Export Timeline data** (stock/Pixel path; other makers may differ).
  - **iOS:** Google Maps → profile picture → Settings → Location & privacy → **Export Timeline data** → Save to Files (`location-history.json`).
- **Two file shapes** (parse both):
  - **Android:** `{semanticSegments, rawSignals, userLocationProfile}`.
    - Each segment has `startTime`/`endTime` (ISO with offset), plus a `visit` {`topCandidate`: {`placeId`, `semanticType`, `placeLocation.latLng`}, `probability`}, an `activity` {`start`, `end`, `distanceMeters`, `topCandidate.type`}, or a `timelinePath`.
    - Coordinates are strings like `"50.0506312°, 14.3439906°"`.
    - `userLocationProfile.frequentPlaces` labels HOME/WORK.
  - **iOS:** a bare array, `"geo:45.4642,9.1900"` coordinates, `placeID`, numbers as strings, and path points as minute offsets.
  - Sources: https://time-mile.com/guides/timeline-json-format/ · https://dawarich.app/blog/whats-inside-your-google-timeline-export/
  - Don't add up `timelinePath` and activity distances: they overlap.

## Design
1. **Import:** Events › Import Timeline takes the JSON file, and it's parsed locally.
   - The raw file goes to `data/imports/` (gitignored, never in the world repo), and you can delete it after import.
   - No coordinates ever enter git.
2. **Match places once:**
   - The import lists the places you visit most (cluster visits by `placeId`, else within 75 m), with times and counts: "Mon–Fri 08:40–18:00, 41 visits".
   - You link each one to a lastseen place: Office, Gym, Tennis club, or "Home", or "ignore".
   - Links live in `places-link.yaml` in the world repo, but **only the `placeId` and a rounded label**, never coordinates. The link is one commit.
3. **Suggested events:**
   - For each visit to a linked place there are two suggestions: the trip out (that place's routine, or the items its last event moved) at `startTime`, and the way back at `endTime`.
   - They wait in a review queue (Events › From Timeline) and are **never applied silently**.
   - Accepting makes ordinary 021 events with `source: timeline`, back-dated: `from` is where things were at that time (021 already does this). Many can be accepted in one go, still as one commit per event.
4. **On an item's page:** "Where you were since you last saw it". Between the item's last sighting and now, it lists the linked places you visited, a hint for the locator. That's display only; the locator model stays 005's until 010.
5. **Re-import:** importing a newer export is idempotent. Visits are keyed by `startTime` + `placeId`, so already-reviewed visits aren't suggested again.

## Scenarios (to write first, red)
- SC-024-01 Both formats parse: the Android and iOS fixtures (hand-written, invented coordinates) give the same visits.
- SC-024-02 Nothing with coordinates reaches git: after import and linking, no file in the world repo contains a latitude; `git log -p | grep -E "°|geo:"` is empty.
- SC-024-03 Frequent places are clustered and labelled: by `placeId`, else within 75 m.
- SC-024-04 Linking a place is one commit; unlinking keeps past events.
- SC-024-05 A Gym visit 18:10–19:40 suggests "Gym" at 18:10 and "Back from Gym" at 19:40; accepting both makes two events, back-dated, with `source: timeline`.
- SC-024-06 Re-importing doesn't repeat reviewed suggestions; deleting the raw import keeps accepted events.
- SC-024-07 Review queue page (manual).

## Non-goals
- A live sync. Google offers no API, and polling the phone would need an app on it.
- Storing your movement history. lastseen keeps only what you accept, as events.
