# 013: gatehouse auth: resource server, BFF gateway, household boundary

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 001–006 (MVP), gatehouse M5 (OAuth2/OIDC + JWKS) and M6 (gateway + BFF)
**Note (2026-12-31):** 065 built the household boundary with accounts of its own, one folder and one app for each home. What's left of this spec is gatehouse as the way to sign in.
**Used by:** 007–012 (every new endpoint follows the scope table below)

## Why
The MVP (006 non-goals) is single-user on localhost with no auth. Photos of a home are among the most sensitive data a person has. Once more than one person uses lastseen, or it listens on anything other than loopback, every request has to be authenticated and confined to one **household**. lastseen should not have its own user table or shared secret. gatehouse is the issuer: the lastseen API validates gatehouse's JWTs through JWKS (an **OAuth2 resource server**), and the web app never holds a token. It talks to the **gatehouse gateway acting as a BFF**, which keeps tokens server-side and gives the browser only an `HttpOnly` session cookie.

## User stories
- As a householder, I want to log in once through gatehouse and use lastseen in the browser, with no token ever visible to JavaScript.
- As a household member, I want to see and change only my household's items, places and photos.
- As the owner, I want to add or remove members, and see who moved an item in the git history without exposing emails.
- As the perception worker (009), I want a machine identity (client credentials) with `home:write`, limited to the households it serves.
- As the developer, I want `auth.mode = off` for local hacking, which is impossible to enable by accident on a non-loopback address.

## Glossary
| Term | Meaning |
|---|---|
| Issuer | gatehouse authorization server, `http://localhost:9000` |
| JWKS | `http://localhost:9000/oauth2/jwks` (public signing keys, `kid`-indexed) |
| Gateway | gatehouse gateway on `http://localhost:8080`. The route `/lastseen/**` goes to `http://localhost:8000/**` with `StripPrefix=1` and `TokenRelay` |
| Principal | A validated token's `(iss, sub)` pair plus its scopes and client id (`azp` or `client_id`) |
| Member | A principal enrolled in a household with a role: `owner`, `member` or `service` |
| Member id | Pseudonymous stable id `m_<first 8 hex of sha256(iss + "|" + sub)>`, used in git trailers and logs |

## Token contract (what the API accepts)
| Check | Rule |
|---|---|
| Transport | `Authorization: Bearer <jwt>` only. Tokens in query strings or cookies are ignored |
| `alg` | Allow-list `RS256`, `ES256` (config). `none`, `HS*` and anything else → 401 |
| Key | Only keys from the configured JWKS URL, selected by `kid`. The `jku`, `x5u`, `jwk` and `x5c` headers are **ignored** |
| `iss` | Exactly `http://localhost:9000` |
| `aud` | Must contain `lastseen-api` (config `auth.audiences`, a list) |
| `exp`, `nbf`, `iat` | Required except `nbf`. Leeway 60 s |
| Scope | `scope` claim as a space-delimited string (RFC 9068) **or** a JSON array (Spring Authorization Server style). `scp` is accepted as an alias |
| `sub` | Required, non-empty |

### Scope → operation table
| Operation | Required |
|---|---|
| `GET`/`HEAD` on `/api/**` (incl. `/api/photos/{sha}`) | `home:read` |
| `POST`/`PUT`/`PATCH`/`DELETE` on `/api/**` | `home:write` |
| `/api/admin/**` (rebuild, seed) and `/api/household/members` writes | `home:write` **and** role `owner` |
| `GET /api/health`, static SPA files | none |

## Household model
```yaml
# data/households/<household-id>/world/members.yaml   (versioned in that household's world repo)
household: {id: hh-main, name: Home}
members:
  - {member: m_3f2a91c0, iss: 'http://localhost:9000', sub: '6a1f…', role: owner,   display: 'JC', added_at: '2026-10-05T19:00:00+01:00'}
  - {member: m_77b0e1d2, iss: 'http://localhost:9000', sub: 'lastseen-perception', role: service, display: 'perception worker', added_at: '…'}
```
- **Storage isolation:** each household has its own world repo, projection DB and blob store: `data/households/<hid>/{world/, lastseen.db, blobs/}`. There is no shared blob store, so one household can never read another's photo by guessing or knowing a sha.
- **Selection:** the header `X-Lastseen-Household: <hid>`. If the principal belongs to exactly one household, the header is optional.
- **Existence is not leaked:** a household or record outside the principal's memberships returns **404** with the same body as a real miss, never 403.
- **Migration:** on first start with 013, the MVP layout `data/{world,lastseen.db,blobs}` is moved into `data/households/default/`. Then `lastseen household bootstrap --sub <sub> --display <name>` makes the first owner. The CLI runs locally only; no HTTP endpoint can create the first owner.

## API (new)
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/me` | – | 200 `{"member":"m_3f2a91c0","households":[{"id":"hh-main","role":"owner"}],"scopes":["home:read","home:write"]}` | 401 |
| GET | `/api/household/members` | – | 200 `[{member, role, display, added_at}]` (no `sub`) | 401, 403 |
| POST | `/api/household/members` | `{"sub":"…","role":"member","display":"Sam"}` | 201 member (+`commit`) | 403 `not_owner`, 409 `already_member` |
| DELETE | `/api/household/members/{member}` | – | 204 (+commit) | 403, 409 `last_owner` |
| GET | `/api/health` | – | 200 `{"status":"ok","auth":"required","jwks":"fresh"\|"stale"\|"unavailable"}` | |

Error responses keep the MVP shape `{"error": "<code>", "detail": "…"}` and add RFC 6750 headers:
```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer error="invalid_token", error_description="token expired"
{"error":"invalid_token","detail":"token expired"}

HTTP/1.1 403 Forbidden
WWW-Authenticate: Bearer error="insufficient_scope", scope="home:write"
{"error":"insufficient_scope","detail":"home:write required"}
```

## Config (`lastseen.toml` `[auth]`, env overrides `LASTSEEN_AUTH_*`)
```toml
[auth]
mode = "required"                     # "required" | "off"
issuer = "http://localhost:9000"
jwks_url = "http://localhost:9000/oauth2/jwks"
audiences = ["lastseen-api"]
algorithms = ["RS256", "ES256"]
leeway_s = 60
jwks_cache_ttl_s = 300                # refresh cached keys after this
jwks_stale_grace_s = 3600             # keep using cached keys when JWKS is down, up to this age
jwks_min_refetch_interval_s = 30      # an unknown kid triggers at most one refetch per interval
require_typ_at_jwt = false            # set true once gatehouse emits typ=at+jwt
bind_host = "127.0.0.1"
```

## Scenarios

### SC-013-01 Valid token reads the household
Given a token from the issuer with `aud` = `lastseen-api`, scope `home:read`, and a `sub` that is a member of `hh-main`
When  I GET `/api/items` with `Authorization: Bearer <token>`
Then  the response is 200 with only `hh-main`'s items

### SC-013-02 Missing or malformed token
When  I GET `/api/items` with no `Authorization` header, or with `Bearer not-a-jwt`
Then  the response is 401 `invalid_token` with a `WWW-Authenticate: Bearer` header
And   no item data is in the body

### SC-013-03 Write needs home:write
Given a valid token with only `home:read`
When  I POST `/api/sightings`
Then  the response is 403 `insufficient_scope` with `scope="home:write"` in `WWW-Authenticate`
And   no commit is created in the world repo

### SC-013-04 Algorithm confusion is rejected
Given a token with header `alg: none`, or one signed HS256 using the issuer's public key as the HMAC secret
When  it is presented to any `/api/**` endpoint
Then  the response is 401 `invalid_token`

### SC-013-05 Attacker-supplied key URLs are ignored
Given a token signed by an attacker key with header `jku: http://evil.test/jwks.json` (and, separately, an embedded `jwk`)
When  it is presented
Then  the response is 401 and no HTTP request is made to `evil.test`

### SC-013-06 Wrong issuer, wrong audience, expired
When  a token has `iss` = `http://localhost:9001`, or `aud` = `docpilot-api`, or `exp` 61 s in the past
Then  each is rejected with 401 `invalid_token`
And   a token with `exp` 59 s in the past is accepted (leeway)

### SC-013-07 Key rotation mid-flight
Given the API has cached JWKS `{k1}` and gatehouse rotates to `{k1, k2}`, then signs with `k2`
When  a `k2` token arrives
Then  the API refetches JWKS once and accepts it
And   a burst of 50 tokens with unknown `kid` `k9` causes at most 1 JWKS fetch per 30 s, and all 50 get 401

### SC-013-08 JWKS outage fails safe
Given JWKS was fetched 10 minutes ago and gatehouse is now down
Then  tokens signed with cached keys are still accepted, and `/api/health` reports `jwks: "stale"`
Given the API has just started and JWKS has never been fetched
Then  every protected request gets 503 `auth_unavailable`, **never** an unauthenticated pass-through

### SC-013-09 Both scope claim shapes work
Given one token with `"scope": "home:read home:write"` and one with `"scope": ["home:read","home:write"]`
Then  both authorise `POST /api/sightings`

### SC-013-10 Cross-household access looks like a miss
Given member A of `hh-main` and item `passport` in household `hh-other`
When  A GETs `/api/items/passport` with `X-Lastseen-Household: hh-other`
Then  the response is 404 `not_found`, with the same body as an item that doesn't exist anywhere
And   GET `/api/photos/<sha of a hh-other photo>` also returns 404

### SC-013-11 Household selection
Given a principal that belongs to two households
When  it calls `/api/items` without `X-Lastseen-Household`
Then  the response is 409 `household_required`, listing only the ids of its own households

### SC-013-12 Owner-only operations
Given a `member` (not `owner`) with `home:write`
When  they POST `/api/admin/rebuild` or `/api/household/members`
Then  the response is 403 `not_owner`
And   removing the last owner returns 409 `last_owner`

### SC-013-13 Git records who, pseudonymously
When  member `m_3f2a91c0` posts a sighting
Then  the commit message has the trailer `Lastseen-Actor: m_3f2a91c0`
And   no email, name or raw `sub` appears in any commit message or world file except `members.yaml`

### SC-013-14 BFF: the browser never sees a token
Given the web app is loaded from `http://localhost:8080/lastseen/`
When  I log in and search
Then  every API call goes to `/lastseen/api/...` with only the gateway session cookie (`HttpOnly`, `SameSite=Lax`)
And   no `Authorization` header, `access_token` or `id_token` appears in JS-readable storage, the DOM or browser-visible responses (a Playwright test inspects `localStorage`, `sessionStorage`, `document.cookie` and network responses)

### SC-013-15 BFF CSRF
Given a logged-in browser session
When  a POST to `/lastseen/api/sightings` arrives without a valid `X-XSRF-TOKEN` header matching the `XSRF-TOKEN` cookie
Then  the gateway rejects it with 403 and the API never receives it
And   the web app sends `X-XSRF-TOKEN` on every mutating request

### SC-013-16 Session expiry in the SPA
Given the gateway session has expired
When  the SPA's next API call gets 401
Then  the SPA navigates to the configured login URL and returns to the same hash route after login

### SC-013-17 Forwarded identity headers are not trusted
When  a request reaches the API with `X-Forwarded-User: owner`, `X-User` or `Remote-User` headers and no valid bearer token
Then  it is 401. The API only trusts the validated JWT, even behind the gateway

### SC-013-18 Auth off is loopback-only
Given `auth.mode = "off"` and `bind_host = "0.0.0.0"`
When  the server starts
Then  it exits with code 2 and the message `auth.mode=off is only allowed on a loopback address`
And   with `bind_host = "127.0.0.1"` it starts, logs a WARNING on every start, and acts as member `m_local` (owner of `default`)

### SC-013-19 Machine client for perception
Given the perception worker gets a client-credentials token (`sub` = `lastseen-perception`, scope `home:read home:write`) and is a `service` member of `hh-main`
Then  it can POST `/api/sightings` with `source: "detector"` in `hh-main`
And   it gets 403 `not_owner` on `/api/admin/**` and 404 in any other household

### SC-013-20 Tokens are never logged
Given DEBUG logging
When  any authenticated or rejected request is processed
Then  no log line contains the bearer token or its signature segment (a test greps captured logs for the token string and for `eyJ`)

## Non-goals
- Implementing any OAuth flow inside lastseen. Login, consent, refresh and logout belong to gatehouse and its gateway.
- A lastseen user table with passwords. The only identity data kept is `members.yaml`.
- Fine-grained per-room permissions ("guests can't see the bedroom"). The household is the only boundary in this spec.
- mTLS or DPoP sender-constrained tokens (a gatehouse stretch goal).
- Deploying outside localhost. The URLs are local-dev defaults, and production values come from config.

## Constraints
- Library: **PyJWT** (`pyjwt[crypto]`, MIT) with `PyJWKClient`, or `authlib` (BSD-3). No hand-rolled signature verification in lastseen (that lives in gatehouse `jwt-lab`).
- Validation adds ≤ 2 ms p99 per request with a warm JWKS cache (measured in a benchmark test, reported not enforced).
- Every endpoint in 007–012 declares its scope in this spec's table style, and a test enumerates FastAPI routes to prove no `/api/**` route lacks an auth dependency.

## Open questions
- [x] Audience: resolved by gatehouse `docs/contract.md`: access tokens for `home:*` scopes carry `aud: ["lastseen-api"]`, and tokens are `typ: at+jwt`. Validate both.
- [ ] The exact gateway login path (Spring default `/oauth2/authorization/{registrationId}`) and logout path. The SPA reads them from `VITE_LOGIN_URL` / `VITE_LOGOUT_URL`.
- [ ] Should `members.yaml` live in the world repo (auditable history) or a separate `auth.db`? This spec chooses the world repo. Revisit if the world repo is ever pushed to a remote shared with non-members.
