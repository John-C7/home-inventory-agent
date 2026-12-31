# 062: Plan

1. `backend/lastseen/catalog.py`: the rule, the front page, one collection, versions of a picture. The wardrobe uses its rows.
2. `digitise.py`: where a photo is added decides what's suggested and what may be saved.
3. `web/src/pages/Catalog.tsx` and `Collection.tsx`, `ClosetAdd` for all three, `lib/thingArt.ts` for the drawings.
4. `mobile/src/core/collections.ts`: the same rule for the phone's own copy.

## Deviations
- The sample home that `make seed` loads has eight desk things more. The small one the tests use is unchanged.
- `test_what_happened_last_is_where_a_thing_is` (060) had a fixed date in it and failed from Dec 30 on. It now counts from today.
