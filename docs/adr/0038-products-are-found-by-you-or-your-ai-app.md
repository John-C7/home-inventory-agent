# ADR-0038: Products are found by you or your own AI app, never looked up by lastseen

**Status:** accepted   **Date:** 2026-12-31   **Spec:** 067

## Context
A link to the real product makes buying again, sharing and better pictures easy. Something has to find it.

## Options
1. **A lookup service** (barcode databases, visual search). Quick, but each wants a key or an account, costs money or has small free limits, covers clothes
   badly, and learns everything you own.
2. **lastseen opens shop pages** to read names and prices. Shops block programs, and a server that opens addresses people type can be made to open the wrong ones.
3. **You, or the AI app you already use.** You type or scan what's on the label, or carry photos and words to an app that can search the web, and
   carry its answer back. The same way the pictures go (ADR-0035).

## Decision
Option 3. An answer is a proposal: read strictly, never ticked for you, and only filling what's empty. Addresses are checked by their form alone.

## Consequences
- Nothing leaves without you, and there's no key, account or cost.
- It takes a few steps, and an AI app can invent an address. So every find has to be opened by a person.
- No prices, and a link can go stale without lastseen knowing.

## Revisit when
A lookup that runs on this computer covers everyday things, or you bring your own key for one.
