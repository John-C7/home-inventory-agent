# 013 plan: gatehouse auth

## Components touched
| Area | Change |
|---|---|
| `backend/lastseen/auth/` (new) | `settings.py` (the `[auth]` config), `jwks.py` (cached key set with the refetch rate limit), `tokens.py` (validate → `Principal`), `deps.py` (FastAPI dependencies `principal()`, `require_scope(s)`, `require_owner()`, `household_ctx()`) |
| `backend/lastseen/households.py` (new) | Load `members.yaml` from every `data/households/*/world/`, build the index `(iss, sub) → [(hid, role)]`, and handle add/remove member with a commit |
| App factory | Resolve the per-household `data/` root from `household_ctx()`. The world repo, projection DB and blob store become per-request dependencies instead of module globals |
| All routers (001–012) | Attach `Depends(require_scope(...))` as the scope table says. The route-audit test enforces it |
| World repo writer | Add the `Lastseen-Actor: <member-id>` trailer to every commit |
| `web/` | Relative API base (`api/…`, not `/api/…`) so the app works both at `/` and at `/lastseen/`. Send `X-XSRF-TOKEN` from the `XSRF-TOKEN` cookie. Handle 401 by redirecting to `VITE_LOGIN_URL`. Add a `#/household` page (members list, owner can add or remove) |
| gatehouse (other repo) | Register the client `lastseen-web` (BFF, auth code), the scopes `home:read` and `home:write`, and the client `lastseen-perception` (client_credentials). Add the gateway route. **Out of this repo's scope, but listed so the demo works** |

## Request flow (BFF)
```
browser ──cookie──► gateway :8080 /lastseen/api/items
                     │ session → access token (refreshes if needed)
                     │ StripPrefix=1, TokenRelay → Authorization: Bearer <jwt>
                     ▼
               lastseen API :8000 /api/items
                     │ jwks cache (kid) → verify sig, iss, aud, exp, scope
                     │ (iss,sub) → memberships → household_ctx(hid)
                     ▼
               data/households/<hid>/{world, lastseen.db, blobs}
```

Gateway route (it lives in gatehouse; shown for reference):
```yaml
spring.cloud.gateway.server.webflux.routes:
  - id: lastseen
    uri: http://localhost:8000
    predicates: [Path=/lastseen/**]
    filters: [StripPrefix=1, TokenRelay=, SaveSession]
```

## Principal and validation (illustrative)
```python
@dataclass(frozen=True)
class Principal:
    iss: str; sub: str; client_id: str | None
    scopes: frozenset[str]; member_id: str      # m_<sha256(iss|sub)[:8]>

def parse_scopes(claims) -> frozenset[str]:
    raw = claims.get("scope", claims.get("scp", ""))
    return frozenset(raw.split() if isinstance(raw, str) else raw)
```
`jwt.decode(token, key, algorithms=cfg.algorithms, audience=cfg.audiences, issuer=cfg.issuer, leeway=cfg.leeway_s, options={"require": ["exp", "iat", "sub"]})`. The key comes from our own `KeySet.get(kid)`, **never** from the token headers.

## JWKS cache behaviour
| State | Behaviour |
|---|---|
| Fresh (age < `jwks_cache_ttl_s`) | Use the cache. An unknown `kid` → refetch if the last fetch was ≥ `jwks_min_refetch_interval_s` ago, else 401 |
| Stale (TTL < age < TTL + grace), fetch fails | Keep using the cache. Health reports `stale` |
| Older than the grace period, or never fetched, and the fetch fails | 503 `auth_unavailable` |
Fetch timeout 2 s. Only one fetch runs at a time (an asyncio lock), and concurrent requests await it.

## Data migration
1. On startup, if `data/world/.git` exists and `data/households/` doesn't: move `data/{world,lastseen.db,blobs}` → `data/households/default/`, and write `members.yaml` with no members.
2. `lastseen household bootstrap --sub <sub> [--household default] [--display "..."]` adds the first owner and commits `member: add m_xxxx (owner)`.
3. Rebuilding the projection is unaffected: each household rebuilds from its own repo.

## Testing approach
- **Test issuer fixture:**
  - Generates RSA and EC keys and serves a JWKS on an ephemeral localhost port (a `http.server` thread).
  - Provides `mint(sub, scopes, aud, iss, exp_delta, kid, alg, headers)`.
  - It never calls the real gatehouse.
- **Attack tests** (SC-013-04/05/06/17): sign with the wrong key, use `alg: none` or HS256 with the public PEM as the secret, set `jku` to a URL that a spy server records, and send forged forwarded headers.
- **Route audit:** walk `app.routes`, and assert every `/api/**` route except `/api/health` has a scope dependency.
- **BFF (SC-013-14/15/16):** a Playwright test against the gateway plus gatehouse in docker compose. It's marked `@pytest.mark.e2e`, and it's skipped when gatehouse isn't running.
- **Log hygiene (SC-013-20):** `caplog` at DEBUG. Grep for the token and for `eyJ`.

## Risks
- **Breaking the MVP's tests:** add a pytest fixture that runs with `auth.mode=off` on loopback, and new auth tests that run with `required`.
- **Global state:** per-household paths turn module-level singletons into dependencies. Do that refactor first, in its own commit, with every test still green.
- **The gateway body-size limit** may be below the 20 MB photo limit (SC-003-07). Configure it in the gateway, and document it.

## ADRs to write
- ADR: the household as the authorisation boundary, with per-household storage (vs a shared blob store with row-level checks).
- ADR: `members.yaml` in git vs an auth DB.
