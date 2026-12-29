# 061: The phone app, first version

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-29
**Depends on:** 059 (a key per device), 060 (send it twice, save it once)
**Decisions:** ADR-0033

## Why
You put things down while walking around, with a phone in your hand and the computer asleep. The installed web page (054) needs the computer
for everything. This is an app that doesn't.

## What you get
A React Native app in `mobile/`, for Android and iPhone:
- **Pair** by scanning the code on the computer's Your phone page, or by typing the address and the code.
- **Find** a thing and where it was last seen, with typing mistakes and all, at once and without the computer.
- **Say where it is:** two taps on a thing. Or "It's still here", or "I looked, it's not here". Each has Undo.
- **Add** a thing with its place, and **change its notes.**
- **It keeps working when the computer is off.** What you do waits on the phone, survives closing the app, and is sent in order later, with the time you
  did it.
- **This phone** shows what waits, what the computer refused and why, and what was changed on both sides, for you to choose.

How it stays right:

```mermaid
flowchart LR
  tap["You tap"] --> box["Outbox<br/>written down first"] --> see["You see it at once"]
  box -- "oldest first, each with its own id" --> pc["lastseen on<br/>your computer"]
  pc -- "saved, or saved before" --> pull["What changed since<br/>my commit?"] --> copy["The phone's copy"] --> see
  pc -- "no answer" --> later["Try the very same<br/>request again later"] --> box
  pc -- "went wrong 5 times" --> unsure["Maybe saved, maybe not:<br/>you can try again"]
  pc -- "refused" --> you["Set aside, shown to you.<br/>The rest goes on"]
```

## Later
Photos, packing lists and routines, lost mode, lending, QR labels, reminders on the phone, editing more than notes, and an app you can install without
Expo Go (it needs a signing key of yours, and for an iPhone a paid Apple account).

## Scenarios

### SC-061-01 Pairing
When  I scan the code, or type the address and the code
Then  the phone gets a key and a copy of the home, and the key is kept in the phone's own safe place, not with the copy
And   only an https address is accepted, another QR code is refused with a sentence, and a code works once

### SC-061-02 Without the computer
Given a phone that was paired once
When  the computer can't be reached
Then  I can still find things and log them, also after closing and opening the app
And   later each change is sent in order, with the time it happened, even if the phone's clock was wrong
And   the app never says a change is noted when the phone couldn't write it down, and never takes an outbox it can't read for an empty one

### SC-061-03 A lost answer
Given a change that arrived while its answer didn't
Then  the very same request is sent again, and it's saved once
And   when the computer has had a problem with it five times, it steps aside as "may or may not be saved", and Try again is still the same request

### SC-061-04 Undo
Then  Undo takes back what hasn't been sent as if it never was, and asks the computer to take back what it has
And   you see the thing as it was at once, also while the computer is away

### SC-061-05 A new thing
Given a thing added while the computer was away
Then  I can move and edit it before the computer knows it
And   a screen that was open before the computer knew it still works after
And   if it's refused, it says why, so does what I did with it, and everything else goes on

### SC-061-06 Changed on both sides
Given notes that were changed on the phone and on the computer
Then  I see both and choose, also when it changed on the computer while I was typing, and two edits in a row on the phone don't clash

### SC-061-07 Staying up to date
Then  the phone's copy equals a fresh one after any change on the computer, and after a squash it gets everything again

### SC-061-08 A phone that was removed
Then  it says so, and what's waiting is kept until it's paired again
And   pairing with another address asks first whether the waiting changes belong there
And   leaving forgets everything, and sends nothing more

### SC-061-09 It looks like lastseen
Then  its colours are the dashboard's, light and dark

### SC-061-10 Every screen fits (manual)
At 390 px wide, light and dark, nothing is cut off or wider than the phone. CI takes the pictures.
