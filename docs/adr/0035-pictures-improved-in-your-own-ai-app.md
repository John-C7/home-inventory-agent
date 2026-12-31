# ADR-0035: Pictures are improved in your own AI app, and carried there and back by hand

**Status:** accepted   **Date:** 2026-12-31   **Spec:** 066

## Context
The owner wants store-quality pictures of clothes and shoes: ironed, evenly lit, on a plain background. That takes a model that edits photos.
lastseen is local only (ADR-0012), sends no photo anywhere (ADR-0025), and has to run well without a graphics card.

What was found on 2026-12-31, on each maker's own pages unless it says otherwise:

| | |
|---|---|
| Claude (app) | reads pictures, doesn't make or edit photos. Writes SVG code, which it can hand over as a file. 20 files in a chat |
| People's Claude wardrobes | Those found use Claude to list clothes and put outfits together, and show cut-out photos. Drawing each garment in code is rarer |
| Gemini (app) | edits photos (18 and over). 10 files in a message, also as a zip of up to 10. 4 pictures from a message, 10 on Pro and Ultra. Downloads at 1K, or 2K on a plan |
| ChatGPT (app) | edits photos, 20 MB each. A zip isn't an ordinary upload. No number of pictures per message is given |
| Gemini API | about $0.04 to $0.13 a picture at 1K, half in batches, no free tier for pictures |
| Open models | FLUX.2 klein 4B (Apache-2.0) edits photos in about 8 GB of graphics memory. TryOffDiff, made for this, has a licence (SSPL) and a research purpose that don't fit |
| Wardrobe apps | Indyx and Acloset improve photos inside their own service; a reviewer of Indyx says colours drift and can't be put right. Google Photos' Wardrobe describes no export. Open source ones call a model with your key or graphics card, and leave checking to you |
| How true they stay | Photoroom, which sells a fix for it, had 850 products redrawn by four models in July 2026: 17% to 29% kept every detail. Lettering and logos went wrong most (20%), then missing parts (13%), patterns (11%) and colours (8%) |

## Options
1. **Carry them by hand**: a pack of pictures and words out, files back. Works with any app, costs nothing more, sends only what you attach.
2. **Call an AI service** with the owner's key. One press, but a price per picture, a key to keep, and photos leaving by themselves.
3. **A model on this computer.** Private, and needs a graphics card.

## Decision
1. It's the only one that keeps both promises, and what's hard about it is also needed by the other two: telling which picture is which, and seeing what changed.

- **Small packs of single pictures**, four by default, because that's what a free Gemini message gives back. A sheet of four is there for speed.
- **JPEG at 1536 px, cut out, on a plain colour.** The colour is the one that garment stands out from most, so the result can be cut out without a model.
- **Matching doesn't trust names.** Apps rename files. A tag in the name helps when it survives; else the look decides, among the few things in the pack only.
- **Results are proposals.** The original is what every round starts from and is compared with. Only a clear match without a remark is ticked, and
  nothing is kept without a press.
- **Two files per improved picture**: the one that came back, and a 480 px cut-out for the shelves, so a big closet stays quick.

- **Claude draws, so it gets a road of its own.** It answers in SVG code. The words carry what lastseen can measure (colours, proportions) and an id per thing, and
  ask for one style, so that drawings fit together. The other choice was to tell people to use another app; the owner uses Claude.
- **Code from outside is rebuilt, not filtered.** `drawings.py` copies only listed elements and attributes into a new tree. The browser, not the server, turns it
  into a picture: an `<img>` runs and loads nothing, it draws better than any small library, and there's no new dependency.
- **A drawing is called one.** Its version is of its own kind, because it isn't what the garment looks like, only a good likeness.

## Consequences
- Some handwork: about two trips per four garments. That's the price of no key and no bill.
- The checks see colour, second colours and outline. They can't read lettering or count buttons, and the page says so.
- The numbers behind the checks were set on drawn clothes. Real photos and real results will move them.
- The table above ages quickly. The page only relies on it for the size of a pack.

## Revisit when
The owner wants one press and accepts a price per picture (option 2 can reuse everything after "results"), or gets a graphics card.
