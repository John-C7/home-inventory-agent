# 004: Plan

## Components
- `search.py` (pure): `query_tokens`, `token_match`, `make_entry`, `score`.
- `service.py`: `_index()` (cached, invalidated on every write), `search()` builds result cards with location, version, previous, likely and answer.

## Risks
- Weight tuning changes rankings silently. Every ranking expectation is a test (004 scenarios).
- Stop words can eat meaningful words ("it", "in"). If nothing is left, fall back to the raw tokens.
