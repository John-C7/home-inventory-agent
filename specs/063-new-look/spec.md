# 063: A new look: pictures first

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-31
**Depends on:** 027 (design system), 062 (every thing has a picture)

## Why
Since 062 everything lastseen tracks has a picture, but only the catalog showed it. The rest was cream paper, serif titles and rows of
text, with ten pages hidden behind More. You recognise a thing, or a drawer, sooner by how it looks than by reading its name.

## What changes
- **Pictures wherever a thing is**: on the answer to "where's my…", on Find's front page (**At hand**: pinned, recent and frequent
  things as pictures instead of three rows of chips), in the list of things, on a thing's page, on Today's tiles, and on Places, where
  each piece of furniture shows what was last seen there.
- **The answer is the largest thing on the page**: the picture on the left, where it is in big type, the rest smaller.
- **A menu down the side** on a computer, in three groups. Every page is one click away; there's no More. A phone keeps its bottom bar.
- **Colours**: cool, light backgrounds, so what stands on them carries the colour. Teal still means an action, amber "last seen".
  Pictures lie on a light plate in both themes, so black and white both show at night too.
- **Type**: IBM Plex Sans Condensed for titles and places, like a label on a drawer, in place of whatever serif the computer had.
  Small labels are in sentence case.
- The phone app takes the same colours (its screens follow in 064).

What stays: no blur, transition or animation (SC-053-15), 44 px targets on touch, contrast as in 027, the same words and keys.

## API
`GET /api/search`: each result's `item` gains `picture` and `color`, to draw it.

## Scenarios

### SC-063-01 The answer shows the thing
Given a search for a thing
Then  its picture is beside the answer, from the photo or drawn in its colour, and the place is in the largest type

### SC-063-02 What you reach for is at hand
Then  Find opens on pictures of pinned, recent and frequent things, at most twelve, and pressing one asks where it is

### SC-063-03 Every page is in the menu
Then  on a computer each page has a link in the side menu and the one you're on is marked; on a phone the bottom bar's More has the rest

### SC-063-04 Furniture shows what's on it
Then  each piece of furniture on Places shows up to six things last seen there, and how many more

### SC-063-05 Nothing overflows, in light or dark (manual)
Then  Find, an answer, All things, a thing, Places and Today fit a phone and a computer without scrolling sideways (`web/e2e/look.spec.ts` checks it and takes the pictures to look at)
