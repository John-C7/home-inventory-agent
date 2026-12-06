# 017 plan: wardrobe

| Piece | Where |
|---|---|
| Category behaviour (`slot`, `wash_after_wears`) and defaults | `taxonomy.py` (`_WARDROBE`), `World.effective()`, `World._category_behaviour()` |
| Item fields `purchase`, `wardrobe` | `service.py` `_purchase()`, `_wardrobe()`, `ITEM_KEYS`, `OPTIONAL_ITEM_KEYS`, `item_yaml()` (omit while empty) |
| Outfits, laundry, wardrobe read model, suggestions | `backend/lastseen/wardrobe.py` (`WardrobeMixin`) |
| Projection | `store.py`: `outfits` (list table), `laundry` (log table) |
| UI | `pages/Wardrobe.tsx`; item page (size, seasons, occasions, price) |

## Decisions
- **Garments are items, not a new entity.** A shirt can be lost too ("where's my navy polo?"), and the locator, search and history all come free.
- **Wearing reuses the uses log** instead of a separate `wears/` log, so "cost per use" and "cost per wear" are the same number, and the Today page shows both.
- **Omit empty optional blocks from YAML.** Old item files stay byte-identical until someone edits them, and diffs don't fill with `purchase: null`. The projection always normalises to every key (`item_doc()`), so rebuild equivalence holds.
