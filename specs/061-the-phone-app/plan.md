# 061: Plan

1. `mobile/src/core`: the client, the copy, the outbox, search. Plain TypeScript, tested against the real backend.
2. `mobile/src/ui/storage.ts`: SQLite for the copy and the outbox, the system's safe place for the key.
3. `mobile/src/app`: find, a thing, where is it, add, this phone, pair.
4. CI: types, tests, the Android bundle, and pictures of every screen.

## Deviations
- The id of a change now also keeps which things it was about (`items` in `ops/`, SQLite schema 14). Without it, a thing added just before a squash
  couldn't be found again by the phone.
- **Nothing was run on a real phone or emulator yet.** The tests run the screens in React Native's test environment, and the pictures come from a browser.
  The first try on a phone is yours: `mobile/README.md`.
- Typed sentences ("keys in the bowl") aren't in this version. They need the computer to understand them.
