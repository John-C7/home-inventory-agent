# ADR-0024: QR labels hold an address and an id, and we draw them ourselves

**Status:** accepted   **Date:** 2026-12-26   **Spec:** 037

## Context
A sticker is read by whoever finds the box, and stays on it for years. lastseen runs on one computer, under a name that
depends on how you reach it (127.0.0.1, a tailnet name).

## Options
1. **What's on the label:** the contents, the box's name, or an id.
2. **Where the code points:** a custom scheme (`lastseen:…`), a public redirect service, or your own lastseen's address.
3. **Who draws it:** an npm package, a web service, or about 200 lines of our own.

## Decision
An id behind your own lastseen's address: `https://my-mac.tail1234.ts.net/#/item/<id>`. A stranger who scans it learns a
name on your private network and gets no answer. (Ids are made from the first name you gave a thing, "winter-box", and the
name is printed beside the code anyway: name a box you'd rather not advertise accordingly.) The id survives renames and moves. A custom scheme needs an app on the
phone, and a redirect service would learn every scan.

The address is a setting of the computer, in `data/config/labels.json`. It isn't in git: it says where lastseen runs, not what's in your home.

We draw the codes. The standard is fixed, only byte mode and ten sizes are needed, and the published values plus reading the
squares back test all of it. No dependency to update, and nothing leaves the browser.

## Consequences
- Move lastseen to another name and old labels point at the old one. Give the new computer the same tailnet name, or print again.
- The page has to warn about 127.0.0.1: a sheet of such labels is wasted.

## Revisit when
lastseen gets a phone app of its own, or an address that never changes.
