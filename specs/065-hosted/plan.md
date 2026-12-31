# 065: Plan

1. `backend/lastseen/accounts.py`: homes, accounts, sessions and invitations in one SQLite file.
2. `backend/lastseen/hosted.py`: `Front`, which every request meets first, and `Homes`, which opens and closes them.
3. `guard.HomeOnly` takes the place of `LocalOnly` in a home on a server; `create_app(address=…)` turns it on.
4. `backend/lastseen/host_cli.py`: `lastseen host serve | list | invite | password | import | backup | models`.
5. Web: `SignInScreen`, `AccountSection`, and `hosted` (`lib/host.ts`), which the server says in the page.
6. `deploy/`: a container, Caddy in front of it, and `try.py`, which CI runs against both.

## Deviations
- 013 wanted no user table here and gatehouse as the only issuer. gatehouse isn't running anywhere yet, so 065 has accounts of its own.
  Only `Front._who` and `/api/account` would change when it is.
- No pytest talks to a real network. The container is tried in CI only.
