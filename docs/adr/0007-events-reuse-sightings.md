# ADR-0007: Events are one commit that reuses sightings, not a new kind of state

**Status:** accepted · **Date:** 2026-10-01

## Context
"Going to the office by car" moves several things at once. The owner wants that moment to be one git commit, with a separate blob for each object, so its changes stay associated. It should be entered by hand, from a photo, or typed.

## Options
1. **A new event store** that the locator would read alongside sightings. That would be a second source of truth about where things are.
2. **An event record plus ordinary sightings, in one commit.** `events/YYYY/MM/DD.jsonl` holds the moment (title, kind, every move from → to). Each object still gets a normal sighting and a rewritten `items/<id>.yaml`, whose `last_seen.event` names the event.

## Decision
Option 2. The locator, search, answers, item versions and history all keep working unchanged, because to them an event is just a set of sightings. The event record adds what sightings can't express:
- the title and kind;
- where each thing came **from**: the last sighting at or before the event's time, so back-dated events are right;
- the link between an outing and its way back.

**The way back** (`return_event`) moves back only the items whose `last_seen.event` is still this event. An item that was moved on, or moved back by hand, isn't touched, and is reported as skipped.

## Consequences
- An event commit touches 2 + n files (events log, sightings log, n item files), so `git show` is the whole trip.
- Event photos follow 003's privacy rules (EXIF stripped). Only the capture time is read first, because it is the event's time.
- Nothing recognises objects in the photo yet (spec 009). The user ticks the items, and suggestions are counts over past events.

## Revisit when
- Detection (009) can propose items from an event photo.
- Scheduled routines are wanted. Recurrence lives in docpilot's ADR-0006 design; reuse it rather than inventing a second one.
