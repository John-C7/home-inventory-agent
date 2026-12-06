# 024 plan (phase 6)

| Piece | Where (planned) |
|---|---|
| Parsers for both export shapes | `backend/lastseen/timeline.py` (pure; fixtures in `tests/fixtures/timeline-{android,ios}.json`, invented) |
| Import, clustering, place links, suggestion queue | `TimelineMixin`; `places-link.yaml`; the raw file in `data/imports/` |
| Accept → events | reuses `create_event` / `run_routine` with `source: timeline`, `at` = visit time |
| UI | Events › Import Timeline, From Timeline (review queue), item page hint |

Order: parsers (SC-024-01) → privacy test (SC-024-02) → clustering → links → suggestions → UI.
