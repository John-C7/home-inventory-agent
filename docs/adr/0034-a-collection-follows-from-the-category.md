# ADR-0034: A collection follows from the category, and a thing keeps versions of its picture

**Status:** accepted   **Date:** 2026-12-31   **Spec:** 062

## Context
The catalog has a wardrobe, a shoe rack and a desk. Something has to say what's in each. And a thing's picture may be made better later,
here or in another app, without losing the one you took.

## Options for what's in a collection
1. **A list of things per collection**, like packing lists. Every new shoe has to be added to it, and it goes stale.
2. **The place**: what's on the desk is on the Desk. True until you take the laptop to work, and then it's gone from the catalog.
3. **The category**, with a word on the thing itself for what the category gets wrong.

## Decision
3. Shoes and clothes always go by their category. Anything else can say `collection: desk` or `none`. The rule is a table of three
category ids; the phone has the same table, and a test compares them.

For pictures: the original photo and the first cut-out stay where they were. Versions made later are listed in `pictures`, and `picture`
names the one that's shown. Every reader asks `closet.picture_of`.

## Consequences
- Moving a category in the tree moves its things to another collection at once.
- An unusual desk (plants, a figurine) takes a press per thing.
- `picture` means "shown" for clothes and "the cut-out" for the rest, until a version is added. `closet.versions_of` hides the difference.
- Anything that lists photos in use must count `picture` and `pictures` (`backup.referenced_blobs` does).

## Revisit when
Someone wants a fourth collection, or one of their own.
