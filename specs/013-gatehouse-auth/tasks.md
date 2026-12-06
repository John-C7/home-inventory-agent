# 013 tasks

Legend: **HAND-WRITTEN — learner implements** (the learning is the point; AI may review afterwards, never write first) · **AI may implement**

| # | Task | Scenarios | Who |
|---|---|---|---|
| T-013-01 | Refactor: turn the world repo, projection DB and blob store into per-request dependencies rooted at a data dir. No behaviour change, all MVP tests green | – | AI may implement |
| T-013-02 | Test issuer fixture: key generation, JWKS server, `mint()` helper | all | AI may implement |
| T-013-03 | **RED:** attack and claim tests, written from the scenarios before any validation code exists (alg none, HS256 confusion, jku/jwk ignored, wrong iss/aud, exp ± leeway, scope shapes, forged forwarded headers) | SC-013-02, 04, 05, 06, 09, 17 | **HAND-WRITTEN — learner implements** (write the attacks yourself; they're the gatehouse lessons applied to a Python resource server) |
| T-013-04 | `[auth]` settings plus the startup guard (off only on loopback) | SC-013-18 | AI may implement |
| T-013-05 | JWKS key set: TTL, stale grace, refetch rate limit, single-flight lock | SC-013-07, 08 | **HAND-WRITTEN — learner implements** (the cache state machine in plan.md) |
| T-013-06 | Token validation → `Principal` using PyJWT with our own key lookup | SC-013-01, 02, 04–06, 09 | AI may implement (after T-013-03 is red) |
| T-013-07 | Scope dependencies, the route-audit test, and scopes attached to every router | SC-013-03, 12 | AI may implement |
| T-013-08 | Household index, `X-Lastseen-Household` selection, and a 404 for foreign households. Data migration and the `bootstrap` CLI | SC-013-10, 11 | **HAND-WRITTEN — learner implements** the `authorize(principal, household, action)` policy function. AI may implement the migration and the CLI |
| T-013-09 | Member endpoints plus the `last_owner` guard | SC-013-12 | AI may implement |
| T-013-10 | Commit trailer `Lastseen-Actor`, and the "no PII in commits" test | SC-013-13 | AI may implement |
| T-013-11 | Machine client support (`service` role), and a perception client helper that caches tokens until `exp − 60 s` | SC-013-19 | AI may implement |
| T-013-12 | Log redaction filter and the log hygiene test | SC-013-20 | AI may implement |
| T-013-13 | Web: relative API base, `X-XSRF-TOKEN`, 401 → login redirect with a return hash, `#/household` page | SC-013-14, 15, 16 | AI may implement |
| T-013-14 | E2E Playwright tests against gatehouse, gateway and lastseen in docker compose | SC-013-14, 15, 16 | AI may implement |
| T-013-15 | ADRs (household boundary, members in git) | – | **HAND-WRITTEN — learner implements** (AI may draft only after you write the options table) |
| T-013-16 | README: the login demo GIF, and a curl showing 401 → 200 with a token | – | AI may implement |
