# ADR-0009: Google data comes in as local imports and suggestions; nothing syncs silently

**Status:** proposed (phase 6, specs 024 and 025) · **Date:** 2026-10-01

## Context
The owner wants Google Maps Timeline and Google Calendar to feed lastseen's events. Facts as of 1 Oct 2026 (sources in specs 024/025):
- **Timeline** has no API and now lives on the phone. The only way out is the user's own JSON export.
- **Calendar** has a proper API with narrow scopes (`calendar.app.created`, `calendar.events.readonly`). Refresh tokens expire after 7 days while an app is in "Testing".
- Google can't subscribe to an ICS feed on localhost.

lastseen keeps the home's state local and in git, and must never put coordinates or tokens there.

## Options
1. **Sync both ways automatically.** Convenient, but it makes Google a second source of truth, needs broad scopes, and puts location data into the world repo.
2. **Imports and suggestions.** Timeline files are parsed locally and become suggested events you accept. The calendar gets lastseen's own events written to a calendar lastseen created (`calendar.app.created`), and is optionally read to nudge routines. Tokens go in the OS keychain; raw imports stay in `data/imports/` (gitignored).

## Decision (proposed)
Option 2. Only accepted events enter git, as ordinary 021 events. Place links store Google's `placeId` and a label, never coordinates. Reading the calendar is opt-in and never runs a routine by itself.

## Consequences
- Each import is a manual step (export on the phone, then upload). This is the price of having no API, and it keeps you in charge of what lastseen learns.
- One OAuth helper and one ICS writer should serve both lastseen and docpilot 011.

## Revisit when
- Google ships a Timeline export API or Data Portability scope.
- lastseen moves off the single Mac (multi-device sync would need a different trust model).
