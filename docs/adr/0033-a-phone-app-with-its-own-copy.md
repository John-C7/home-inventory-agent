# ADR-0033: The phone app is React Native with Expo, and keeps a whole copy

**Status:** accepted   **Date:** 2026-12-29   **Spec:** 061

## Context
ADR-0010 chose a web page on the home screen instead of a native app. It can't do much without the computer, and the computer sleeps. The owner asked for a
React Native app.

## Options
- **How to build it.** Expo: one tool for both systems, and a first try on a phone without Android Studio or a Mac. Bare React Native: more control that
  nothing here needs yet.
- **Where it lives.** Its own repository, or a folder here. One change often touches both sides, and the tests need the real backend.
- **What it keeps.** Only recent answers: small, but then "where are my keys" may be missing just when you need it. Everything but prices, receipts and
  history: a few hundred KB for a home.
- **How it finds things offline.** Ask the computer first and fall back, or always look in the copy. Two ways can give two answers.

## Decision
- **Expo, in `mobile/`.** Expo Go for trying it, an installable build later.
- **A whole copy,** kept right by `GET /api/changes` (ADR-0032). The app always reads its own copy, so it's as fast at home as away.
- **An outbox that's written before you see "done".** Oldest first, the exact request fixed before the first try, and one that's refused is set aside so the
  rest can go on.
- **`src/core` has no React Native in it.** What must not lose data can be tested in seconds, against the real backend and not a stand-in.
- **https only.** The key would be readable on the way otherwise.
- The web page from 054 stays, for the whole dashboard on a phone.

## Consequences
- A lost phone holds a list of your things and places. The phone's own lock protects it. Android leaves it out of
  backups; an iPhone's own backup holds it, without the key. Removing the phone on the computer stops it from getting or
  changing anything more.
- Two ways to search: the computer's is better (it knows habits), the phone's is always there.
- Expo has a new version several times a year, and Expo Go only runs the newest.

## Revisit when
The app needs something Expo doesn't have, or homes grow past what a phone should copy.
