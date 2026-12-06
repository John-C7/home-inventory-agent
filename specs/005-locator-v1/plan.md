# 005: Plan

## Components
- `locator.py` (pure): `likely()`, `top()`, `search_order()`, `bucket()`, `observations()`. Constants at the top.
- `service.py`: `likely(doc)` feeds category behaviour (`effective()`), sightings, checks and the place ancestry.

## Risks
- Uncalibrated. The numbers look plausible but aren't proven. Spec 010's hide-and-seek evaluation is what makes them trustworthy.
- Time-of-day buckets are coarse (6 h). Revisit with more data.
