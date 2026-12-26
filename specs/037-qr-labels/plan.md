# 037 plan: QR labels

| Piece | Where |
|---|---|
| The encoder: byte mode, versions 1–10, four levels, eight masks, pure + vitest | `web/src/lib/qr.ts` |
| Sheets, slots, links, which places, pure + vitest | `web/src/lib/labels.ts` |
| The page: address, pickers, a preview that is the sheet | `web/src/pages/Labels.tsx` |
| The address: checked, saved outside git | `backend/lastseen/labels.py`, `GET`/`PUT /api/labels/base` |
| `#/places/<id>` | `web/src/App.tsx` |
| Real millimetres on paper, a named page without margins | `web/src/styles/pages.css` |

## Decisions
- **The preview is the print.** One markup, sized in a `--mm` unit: a fraction of the screen, or `1mm` on paper.
- **Level M.** It survives 15% damage and keeps the squares of a small sticker about half a millimetre wide.
- **Version 10 is enough.** That's 213 bytes at level M; an address is at most 100 characters and ids are short.

## Deviations
- The older draft (PROMPTS.md) printed labels for things too. A label is for what you can't see into or tell apart.
