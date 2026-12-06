# 046: The assistant pack: your habits, one file for your phone's AI, and its journal back

**Repo:** lastseen   **Status:** done (iteration 6, first slice). Scenarios tagged *(manual)* still need a check by hand (T9)   **Date:** 2026-10-03
**Depends on:** 003 (sightings), 005 (locator), 016/029 (the quick log's sentences), 020 (commit index), 021 (events and
routines), 030 (checks as evidence), 033 (searches), 034 (people, loans, homes), 040 (local only, the write header)

## Why
lastseen knows where things are, but only while it's running on the laptop. "I'm out, on my Pixel, and I want to ask my AI
'where did I leave my water bottle?' and have it know. After a week of using lastseen it has seen my gym days, my office days,
what goes in the bag and where the bottle lands when I'm back. I want all of that in a file my phone's assistant can read,
and when I tell the assistant something moved, I want that to end up back in lastseen without opening it every time."

So lastseen needs to (1) find the patterns in its history, (2) write them, with where everything is now, as one compact file
an AI chat app understands, with instructions for the assistant, and (3) take back what the assistant writes down, safely.

## What you get
**Patterns** (`patterns.py`, pure). From live sightings, events, checks and uses over the last 30, 90 or 365 days:
- **Your week**: for each weekday, the activities that happen on it on at least 40% of those weekdays and at least twice,
  with the usual time ("Mon: Office by car ~08:20 (4 of 4 Mondays) · Gym ~18:15").
- **Activities**: a routine's runs, or events with the same title. Runs, usual days, usual time and its middle half, how long
  it lasts (from its way back), where it goes, and what it takes (things on at least half of the runs, with "12 of 12").
- **Things**: where each thing usually is (places with two or more sightings), where it is at each part of the day at home
  when that differs, what it goes on, what moves with it (the same change, the same place), where it lands back from being
  out ("after trips → By the kettle"), the weekdays it's out, and its last three places.
- **Coverage**: how many days and active days of history there are, and whether that's enough (a week, on at least four days).
  Every pattern says its evidence ("n of m"); nothing is said on fewer than two cases.

**The pack.** `GET /api/context` (JSON, `lastseen.context` v1) and `GET /api/context?format=md` (`LASTSEEN.md`):
1. instructions for the assistant: how to answer "where is…" (the Journal first, then "now", then habits; at most three
   places, with reasons; never invent a place) and how to record a change (one Journal line in a fixed sentence form);
2. every live thing, one line each: where it is now, since when, how sure lastseen is and the next guesses, places ruled out
   since, a loan, its habits, where it lives, when it was last used;
3. the places (rooms with their furniture and spots, places you go, people), your week, the activities, the latest changes;
4. an empty Journal.
No photos, prices, coordinates, geometry or tokens. Options: how far back habits look; people's names as names, initials
or left out (everywhere: places, loans, the diary); notes in or out. About 3,300 tokens for a 33-thing home.

**The journal back.** The assistant writes `- 2026-10-04 08:10 · put water bottle in the car`. Its sentences are the quick
log's (spec 016/029), plus one new one, "keys not in the bag", which is a check, never a sighting. On the Assistant page,
in `lastseen journal FILE`, or through `POST /api/context/journal/preview` you paste the lines, the whole updated file or the
JSON, and see each line as **Ready**, **Already in**, **Fix this** (with why) or **Nothing to record** ("can't find…").
**Import N changes** writes each line as its own commit at the line's time with a `Via: journal <hash>` trailer, so History
shows it came from your assistant and each one has its own Undo. The hash is the line's minute and words, so importing the
same journal twice changes nothing.

**The Assistant page** (`#/assistant`, in the menu and the palette): readiness, the file with its options, download, copy
and a preview, "Set it up on your phone" (Claude app project, or any chat app that takes a file, the project instructions
with Copy), what lastseen learnt (a seven-day grid, the activities and what they take, where things go), and the import.

## Scenarios

### SC-046-01 Patterns find the week and what each activity takes
Given a month with Gym on Mon, Wed and Fri at 18:15, taking the bottle and the shoes, back at 19:45 with the bottle to the kitchen
Then  Gym is 12 runs, usually Mon, Wed, Fri around 18:15, lasting 90 minutes, taking both things 12 of 12 times
And   the week has Gym on Monday and nothing on Tuesday; the bottle lands in the kitchen after trips (12 of 12), goes on Gym and moves with the shoes
And   the rules read "On Mondays you usually do Gym (4 of 4 Mondays), around 18:15." and "For Gym you take Water bottle and Running shoes (12 of 12 times each)."

### SC-046-02 Once is not a habit
Given one gym visit in six days
Then  there are no usual days, no weekday pattern, no "after trips" and no "usual" place from one sighting

### SC-046-03 Coverage says when patterns are ready
Given 4 days of history, then 28
Then  the first isn't ready and says about 3 more days; the second is ready; an empty world says so
And   a month with only four outings is ready but says the week needs more outings

### SC-046-04 The pack has every thing once and nothing private
Then  every live thing appears once (archived ones don't), each with "now" and how sure, and the sample's Gym is usually Mon, Wed, Fri
And   nothing in it is geometry, a photo, a price or a blob
And   with people as initials or left out, the person's name appears nowhere (places, loans, "now", the diary); notes can be left out

### SC-046-05 The file reads in order, ends with the Journal, and is served for download
Then  its sections are Instructions, Things, Places, My week, Activities, Recent changes and Journal, in that order
And   reading the whole file back finds no journal lines (Recent changes never look like one)
And   `?format=md&download=1` is `text/markdown` with `filename="LASTSEEN.md"`; bad options are 422

### SC-046-06 Journal lines are found in a file, a pack or plain text
Then  only lines under `## Journal` count in a Markdown file; "·", "|", "—" and an offset are accepted; a bad date is a problem on its line
And   a JSON pack's `journal` entries and bare lines work too; a line's identity ignores seconds, case and spacing

### SC-046-07 A preview writes nothing and says what each line would do
Then  a known move is Ready ("Water bottle → In the car"), "can't find…" is Nothing to record, an unknown thing and a future time are Fix this, and HEAD is unchanged

### SC-046-08 Importing makes one attributed commit per line, at its time
Then  each line is a commit dated at its time with `Via: journal <hash>`, indexed with its `via`; the thing moved
And   the same journal again is all Already in, and importing it is 422 `nothing_to_import`; rebuild equals the projection

### SC-046-09 "Not in" is a check, never a sighting
Then  "keys not in the bag" parses as a check of House keys at the bag ("House keys: not in your bag"), and applying it adds a check without moving the keys

### SC-046-10 An outing and its way back import together
Then  "going to the gym" then "back from the gym" are both Ready, and importing them makes an event and its way back

### SC-046-11 The import needs the app's header
Then  a write without `X-Lastseen: 1` is 403; with it, importing chosen `refs` works, and a malformed ref is 422

### SC-046-12 The Assistant page's helpers
Then  pack links leave defaults out, readiness fills by days and active days, the week keeps seven days likeliest first, and journal lines and durations are written the pack's way (vitest)

### SC-046-13 The Assistant page (manual)
At 1280 and 390 px, in both themes: readiness, options change the file, download, copy, preview, the steps, the week grid, activities, the import with each status, and Import with a toast

### SC-046-14 A real phone round trip (manual)
Give LASTSEEN.md to an AI chat on a phone; ask where three things are; tell it two changes; paste its journal lines into the page and import them
