# 025 plan (phase 6)

| Piece | Where (planned) |
|---|---|
| OAuth loopback + PKCE, keyring storage | `backend/lastseen/google_auth.py` (`google-auth-oauthlib` and `keyring` as an optional extra: `uv sync --extra google`) |
| Calendar client behind a small interface (so tests use a fake) | `backend/lastseen/gcal.py` |
| Outbox | `data/outbox/*.json`, sent by a background thread with backoff |
| Matching routines to calendar titles | reuses `quick._match_routine` |
| ICS writer | shared with docpilot 011 |

Order: the fake client + outbox (SC-025-03/04) → ICS (SC-025-06) → real OAuth (SC-025-01/02, tested with a fake token endpoint) → in (SC-025-05) → UI.
