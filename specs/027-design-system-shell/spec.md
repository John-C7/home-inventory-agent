# 027: One design system and an app shell that works on a phone

**Repo:** lastseen   **Status:** done (iteration 5). Scenarios tagged *(manual)* are checked by hand   **Date:** 2026-10-01
**Depends on:** 006 (dashboard), 040 (B-04 clear errors, B-11 the `X-Lastseen` header)

## Why
lastseen is used standing in a hallway with a phone in one hand. Iteration 4 made that hard:
- On a phone there was no way to log where something is. "Log a sighting" was hidden under 860 px, and 6 of the
  11 menu links sat off-screen in a strip with no visible scrollbar.
- Most buttons, chips and checkboxes were 13–34 px tall. Inputs were 15 px, so iOS zoomed in on every one.
- Dark mode had white text on amber and on orange (2.0:1 and 2.3:1), and form borders were 1.6:1 in both themes.
- A save said "Saved" for 3.5 seconds and then vanished. Nothing could be undone from the message, errors
  went away just as fast, and a page whose data failed to load said "Loading…" forever.
- Opening a page kept the old scroll position, the tab title was always "lastseen", an unknown address showed
  Find without a word, and dialogs put the cursor on × instead of the first field.
- The stylesheet had 23 font sizes, 17 radii, nine kinds of pill and the dark palette written out twice.

## What you get
**On a phone (under 860 px)** a bar along the bottom: **Find · Today · Log · Map · More**. Log is a round
button in the middle that opens "Log where something is". More opens a sheet with Wardrobe, Lists, Events,
Items, Places, Categories, Organise and History. The top bar keeps a **+** (same dialog) and the settings gear.

**On a computer** the menu is grouped: Find, Today, Map, Lists, Events, Wardrobe, and **More ▾** for Items,
Places, Categories, Organise and History. "Log a sighting" is always in the top bar (a round **+** below
1024 px, where the menu would not fit beside it). A search button opens the command palette.

**Settings** (the gear): Theme **System / Light / Dark**, and **Show git details**, which later slices use to
show or hide commit hashes. Both are remembered in this browser; when the browser won't store them, the app
still works and uses System.

**Messages that can be undone.** A save shows a message with **Undo** for 8 seconds (4 seconds when there's
nothing to undo). Hovering or focusing it pauses the countdown, × closes it, and Ctrl/⌘+Z runs the newest
Undo. Failures are read out at once and stay 8 seconds; one with **Try again** stays until you close it.
This slice offers Undo where the API can already reverse a write: a use or a wear (Today, an item page,
Organise, Wardrobe), and archiving a thing (item page, Organise, Wardrobe), which brings it back. Deleting a
list, a routine or an outfit can't be undone yet, so those ask first in a styled dialog.

**Keyboard.** Ctrl/⌘+K opens a command palette: type "keys", and the first row is the ready quick log
("↵ Log: keys → Key bowl of the entry table, Hall"), then the matching things (↵ open, ⇧↵ Seen it here,
⌥↵ Moved it…), then "Add “keys” as a new item", then pages. Single keys when you're not typing:
`/` search, `l` log, `n` new item, `g f` / `g t` / `g i` / `g m` go to Find / Today / Items / Map, `?` lists them.

**Pages that behave.** Every page sets the tab title ("House keys · lastseen"). A new page starts at the top
with focus on its heading; Back returns to where you were. An unknown address says "Page not found" with a
link to Find. While data loads you see the shape of the page; when it fails you see what went wrong and
**Try again**. When the API stops answering, a banner says so, checks again every 15 seconds, and goes away
by itself once it's back.

**One look.** "Linen and lamp": warm paper, a deep teal for actions, amber for "last seen". Every colour is
defined once with `light-dark()`. Body text is 16 px, every touch target is at least 44 px on a touch
screen, and text is at least 4.5:1 (borders of fields at least 3:1) in both themes.

## Building blocks (web)
| Piece | What |
|---|---|
| `styles/tokens.css` | Colours (`light-dark()`), type, space, radius, shadow, motion and z-index scales |
| `styles/base.css`, `components.css`, `pages.css`, `utilities.css` | In `@layer tokens, base, components, pages, utilities` |
| `components/ui/*` | `Button`, `Chip`, `Pill`, `Card`, `Sheet`, `Dialog`, `PromptDialog`/`ConfirmDialog`, `Tabs`/`TabPanel`, `Segmented`, `Combobox`, `EmptyState`/`ErrorState`, `Skeleton`, `Async`, `Kbd` |
| `lib/toastQueue.ts` | The toast timers as a pure reducer |
| `lib/theme.ts`, `lib/shortcuts.ts`, `lib/palette.ts`, `lib/route.ts`, `lib/refresh.ts`, `lib/combobox.ts` | Pure helpers with unit tests (vitest, dev only) |
| `components/Shell/*`, `CommandPalette.tsx`, `Toasts.tsx` | The shell: top bar, tab bar, More sheet, settings, health banner |

**Scoped refresh.** `changed(message, {scopes, undo})` refreshes only what a write touched (`items`, `places`,
`categories`, `uses`, `events`, `lists`). A write without scopes refreshes everything, as before.

## Scenarios

### SC-027-01 Toast durations and Undo action
Given the pure toastQueue reducer
When  a toast with an Undo action is pushed
Then  it expires after 8000 ms, and a plain toast after 4000 ms
And   an error toast with a Retry action never expires until it is dismissed
And   pausing (hover or focus) stops the countdown, and resuming continues from where it stopped

### SC-027-02 Theme preference survives broken storage
Given theme.ts with a storage stub whose getItem and setItem throw
When  saveTheme('dark') and then readTheme() are called
Then  no exception escapes and readTheme returns 'system'
And   applyTheme sets `dataset.theme` only for 'light' or 'dark', and removes it for 'system'

### SC-027-03 Command palette row order
Given a ready quick preview, 2 search hits and the query "snorkel kit"
When  buildPaletteRows runs
Then  the rows are the quick-log row, hit 1, hit 2, "Add “snorkel kit” as a new item", then the pages that match the query
And   with a preview that isn't ready the quick row is left out

### SC-027-04 Shortcuts ignore typing contexts
Given matchShortcut
When  `l` is pressed with an `<input>` as the target
Then  nothing is returned
And   `g` then `t` within 1 s on the page body returns 'go:today', `?` returns 'help', and Ctrl/⌘+K returns 'palette' even in an input

### SC-027-05 API client maps unreachable and non-JSON errors
Given request() with fetch stubbed to reject with a TypeError
Then  it throws ApiError status 0 code 'api_unreachable'
And   given a 502 text/html body, it throws ApiError 502 whose detail is that text (tags removed)
And   in both cases the `X-Lastseen: 1` header was sent

### SC-027-06 Bottom tab bar on phones (manual)
Given a 375 px wide window
When  any page loads
Then  a fixed bar shows Find, Today, Log, Map and More; Log opens the log dialog; More opens a sheet with the other 8 pages
And   nothing is hidden behind the bar, and the page doesn't scroll sideways

### SC-027-07 Touch targets and no iOS zoom (manual)
Given a touch screen at 390 px
When  the buttons, chips, tabs and checkbox rows on Today, Lists and Items are measured
Then  each is at least 44 px tall and every input's font size is at least 16 px

### SC-027-08 Contrast in both themes
Given the colour tokens in `tokens.css`, for the light and for the dark theme
When  the pairs the stylesheets combine are measured: the error toast, the 3D top label, pills with the pin, ok,
      crit and warn tones, the input borders, body and quiet text, buttons, links, the toast and its Undo, the focus ring
Then  text is at least 4.5:1 and field borders and the focus ring at least 3:1

### SC-027-09 Route changes reset scroll, focus and title (manual)
Given Items scrolled down to row 30
When  an item is opened
Then  the page is at the top, focus is on its heading and the tab title is "House keys · lastseen"
And   Back shows Items at row 30 again, and `#/nope` says "Page not found"

### SC-027-10 Dialog focuses the first field (manual)
Given the Add item dialog
When  it opens
Then  the cursor is in Name, not on ×, and on a 390 px screen it is a sheet from the bottom

### SC-027-11 A write refreshes only what it touched
Given refresh counters for every scope
When  a write bumps `uses`
Then  the key for `['uses']` changes and the key for `['places']` does not
And   a write with no scopes changes every key

### SC-027-12 Place and item pickers filter and group
Given options grouped by room
When  the combobox filter is "drawer"
Then  only matching options remain, still under their room, with the leading (suggested) options first
And   the arrow keys move through them and wrap, skipping nothing

### SC-027-13 Back restores the scroll position, a new page starts at the top
Given the scroll memory
When  a page at 1400 px is left for a new page and Back returns to it
Then  the new page starts at 0 and Back restores 1400
