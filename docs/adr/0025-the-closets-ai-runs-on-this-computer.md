# ADR-0025: The closet's AI runs on this computer, and is optional

**Status:** accepted   **Date:** 2026-12-27   **Spec:** 053

## Context
Naming clothes in photos needs a model. lastseen is local only (ADR-0012), photos may show a person or a home, and it has to
work on a computer without a graphics card.

## Options
1. **A cloud model** (Claude, GPT). Better words, a key and a price per photo, and every photo leaves the computer.
2. **Small models here**, through onnxruntime on the processor.
3. **No model**: cut out plain backgrounds, type the rest.

## Decision
2, falling back to 3. The owner chose it. U²-Netp (Apache-2.0, 4.6 MB) finds the garment; the picture half of Marqo
FashionSigLIP (Apache-2.0, 61 MB in 4 bits) turns the cut-out into a vector, which is compared with vectors of the words in
`closet_labels.json`. Those were worked out once with the text half, which nobody has to download.

The models aren't in git and never download by themselves: `make models` fetches them from pinned addresses and checks each
sha256. Everything a model says is a suggestion in a field you can change.

## Consequences
- One more dependency, onnxruntime, and what it needs. It's imported only when a photo is looked at.
- Changing a word in `closet_labels.json` means working the vectors out again; a test fails until they match in number.
- @RESULTS@
- Intel Macs have no current onnxruntime wheel, so there the closet uses option 3.

## Revisit when
lastseen gets its perception service (specs 007–012), which would share the runtime; or Google Photos lets apps read its Wardrobe.
