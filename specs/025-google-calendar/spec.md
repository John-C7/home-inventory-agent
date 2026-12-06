# 025: Google Calendar: events out, plans in

**Repo:** lastseen   **Status:** planned (phase 6)   **Date:** 2026-10-01
**Depends on:** 021 (events, routines); shares calendar code with docpilot 011 (reminders calendar)
**Decisions:** ADR-0009 (proposed)

## Why
- **Out:** your events ("Gym 18:15–19:45, took water bottle, headphones, running shoes") show up in your calendar next to everything else.
- **In:** a calendar entry like "Tennis with Sam, Sat 10:00" becomes a packing nudge that morning: "Tennis at 10: racket (Wardrobe › Top shelf), balls, water bottle (Bag)".

## What's possible (checked 1 Oct 2026)
- **OAuth for a desktop app:** the loopback redirect (`http://127.0.0.1:<port>`) with PKCE is Google's recommended flow for desktop apps. The copy-paste flow is gone. https://developers.google.com/identity/protocols/oauth2/native-app
- **Least-privilege scopes** (Google's scope page, updated 3 Sep 2026; https://developers.google.com/workspace/calendar/api/auth):
  - `calendar.app.created`: create a secondary calendar and manage events only on it. This is all **out** needs.
  - `calendar.events.readonly`: read events on all your calendars. This is what **in** needs, and it's optional.
  - Also available: `calendar.events.owned` and `calendar.calendarlist.readonly`.
- **Testing mode:** an External app in "Testing" gets refresh tokens that **expire after 7 days**. Personal use with fewer than 100 users needs no verification, but shows the "unverified app" warning. Publishing to "In production" unverified avoids the 7-day expiry; confirm that in your own Cloud project. https://developers.google.com/identity/protocols/oauth2
- **ICS subscriptions can't point at localhost.** Google fetches "From URL" calendars from its own servers, the calendar must be public, and Google publishes no refresh interval (reported as 8–24 h). So use the API, or a one-off `.ics` download. https://support.google.com/calendar/answer/37100

## Design
1. **Connect** (Settings › Calendar): you create your own OAuth client in Google Cloud ("Desktop app"), and its client id goes in `data/config/google.json` (gitignored).
   - lastseen runs the loopback + PKCE flow and stores the refresh token in the **macOS Keychain** (`keyring`), never in `data/`.
   - It asks for `calendar.app.created`, plus `calendar.events.readonly` only if you turn on "Read my calendar".
2. **Out:**
   - lastseen creates one calendar, "lastseen". Each event (021) becomes a calendar event with the title, start and end (the way back's time), a description listing the moves, and a link to `http://127.0.0.1:8000/#/events`.
   - Writes are queued in `data/outbox/` (gitignored) and retried, so lastseen works offline.
   - A deleted lastseen event stays; nothing in lastseen is ever deleted by the calendar.
3. **In** (optional):
   - Every 30 minutes, upcoming events (next 36 h) whose title matches a routine name are read: fuzzy matching, as in the quick log, plus your own per-routine keywords.
   - Matches show on Today as "Coming up: Tennis at 10:00", with the routine's checklist and where each thing is. Tapping it runs the routine (021) at the event's start.
   - Nothing runs automatically.
4. **Without Google:** "Download .ics" exports events from the Events page as a file.
5. **Share with docpilot 011:** the ICS writer and the OAuth helper should be one small package, used by both. See docpilot's recurrence ADR before writing a second one.

## Scenarios (to write first, red)
- SC-025-01 The OAuth flow uses a loopback redirect with PKCE (S256); the token goes to the keyring; nothing secret is in `data/` or git.
- SC-025-02 Only `calendar.app.created` is requested until "Read my calendar" is on.
- SC-025-03 An event becomes one calendar event with the right times, moves in the description, and a link (fake Google client).
- SC-025-04 Offline: writes queue in the outbox and are sent once, without duplicates, when the network is back.
- SC-025-05 "Tennis with Sam" tomorrow at 10:00 matches the Tennis routine and appears on Today with its checklist; it doesn't run by itself.
- SC-025-06 .ics export validates against RFC 5545 (one VEVENT per event, UTC times, stable UIDs).
- SC-025-07 Settings › Calendar (manual): connect, disconnect (revokes the token), last sync.

## Non-goals
- Editing lastseen events from the calendar (one-way out).
- Other calendar providers (the .ics export covers them).
