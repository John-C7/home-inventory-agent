# ADR-0031: A device's key signs its changes, and an app keeps its key itself

**Status:** accepted   **Date:** 2026-12-29   **Spec:** 059

## Context
ADR-0026 gave each phone a key, in a cookie. Three things were left. `By:` came from a header anyone could fill in. The API token was
refused nothing but the list of phones, though it's one secret for any script. And a native app isn't a browser: whether a cookie
survives there depends on the system's own network code.

## Options
For the app's key: **a cookie** (nothing to change, but out of the app's control), **signed requests** (a stolen request can't be reused,
but https over your own network already covers that) or **the key in a header**, kept by the app in the phone's secure storage.

## Decision
- **The key in a header,** `Authorization: Bearer`, for an app that says it's one when it pairs. Browsers keep the cookie, which page
  scripts can't read.
- **`By:` comes from the key** for every other device. Names are unique on this computer, and can be changed there. On this computer the
  dashboard's own name for you still counts, because whoever sits there can do anything.
- **Tailscale's name headers no longer sign anything.** They name an account, and only mean something if nothing else can send them.
- **The token has a phone's reach,** signed "API token".
- **Editing and deleting small things stays allowed from a phone.** The design had deletes only on the computer. But 054 already gave the
  phone's pages the whole app, git keeps what was deleted, and moving house with a phone that can't remove a list is no use. What stays on
  the computer is what git can't bring back, or what decides where your data goes.
- The sign-in part of the git remote's address is hidden in every answer.

## Consequences
- Older changes signed by Tailscale's headers keep their names.
- A script that used the token from another device to press Compact or change reminders has to run on the computer now.
- An app that loses its key pairs again.

## Revisit when
013 brings accounts for people, not devices.
