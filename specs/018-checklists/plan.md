# 018 plan: checklists

| Piece | Where |
|---|---|
| Lists CRUD, row view, pack | `backend/lastseen/lists.py` (`ListsMixin`) |
| Projection | `store.py` list table `lists`, rebuilt from `lists.yaml` |
| UI | `pages/Lists.tsx` |

## Decisions
- **Packing is a sighting, not a checkbox state.** A stored "ticked" state goes stale the moment you unpack. Asking where each item was last seen is always current and needs no reset button.
- **The target is a normal place**, usually a virtual one (Bag, Car), so "Gym bag" or "Suitcase" can be places too.
