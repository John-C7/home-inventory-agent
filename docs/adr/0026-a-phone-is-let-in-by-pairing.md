# ADR-0026: A phone is let in by pairing, and its key is a cookie

**Status:** accepted (ADR-0031 adds who signs a change, and a key for an app)   **Date:** 2026-12-27   **Spec:** 054

## Context
`tailscale serve` passes your own devices' requests to 127.0.0.1. Until now the name in `Host` decided who was local, and any
other allowed name could do everything unless `LASTSEEN_API_TOKEN` was set, which the pages can't send. Two problems:
- a tailnet can hold more devices than you mean to trust (a shared one, an old laptop);
- a proxy that forwards whatever `Host` it was sent would let a device call itself `127.0.0.1`.

## Options
1. **The API token, typed into the phone.** One secret for everything; can't remove one phone; pictures (`<img>`) can't send it.
2. **Trust Tailscale's identity headers.** No code to scan, but it ties the login to one product, and those headers only mean
   something if nothing else can reach the port.
3. **Pair each device with a one-time code, and keep its key in a cookie.**

## Decision
Option 3.
- **This computer** is a loopback `Host` *and* no forwarding header (`Forwarded`, `X-Forwarded-*`, `Tailscale-*`). Anything else is
  another device and needs a key.
- A code is 8 characters from 31, lives 10 minutes in memory, works once, and dies after 5 wrong tries.
- The key is 32 random bytes in an HttpOnly, SameSite=Strict cookie, so page scripts can't read it and pictures work. The server
  keeps its SHA-256 only. `X-Lastseen` and the `Origin` check stay, so the cookie doesn't open cross-site writes.
- What can't be undone, or changes where data goes, answers only on the computer, whoever is paired.

## Consequences
- Anyone who used the pages over a tailnet before has to pair once.
- A stolen unlocked phone is in until you remove it on the computer.
- The cookie lasts 400 days, the longest Chrome allows; then the phone pairs again.
- Another program on this computer is trusted as before (ADR-0012).

## Revisit when
013 brings accounts, or lastseen listens on anything but loopback.
