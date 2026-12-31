# 066: Plan

1. **Pictures and words** (`studio.py`, pure): what goes out, how a sheet comes apart, what a look is, how far two are apart, what changed.
2. **Packs** (`studio_packs.py`): what went out is remembered in `data/config/studio.json`; results are kept as photos; yes is one commit.
3. **Placing** (`web/src/lib/studio.ts`, pure): all of a pack's pictures at once.
4. **Claude** (`drawings.py`, pure): the words with measured colours, and the way back from code to clean drawings. `web/src/lib/drawing.ts` makes pictures of them.
5. **Page** (`Studio.tsx`) and the versions on a thing's page (`PictureVersions.tsx`).

## Deviations
- `WebP` is saved with one step less effort: on the machine this was built on that took 0.05 s instead of 3, for 1% more bytes.
- Three separate reviews found 40 points before the merge; the fixes and their tests are in the same commit.
- **Claude was added before the merge**, when the owner asked for it. Twelve garments were drawn by Claude from the pack's own words and pictures, without a look at the
  result in between, and read back through this code: 11 were nearest their own garment. The twelfth's photo was cut out badly. Outlines, colours, stripes, buttons, a lettered print and an
  appliqué came through well. A floral became a tidy repeat, a photo print a simple picture, and a check was estimated, not counted. That was Claude working on files, not the Claude app
  itself, and other Claude models may draw more plainly.
- **Gemini and ChatGPT weren't tried end to end.** What comes back in those tests is drawn. The first real round is the owner's, and may move the limits in
  `studio.changes` and `lib/studio.ts`.
- The phone app (061) doesn't have this yet. On a phone, lastseen's web page does, and shares pictures straight to an app where the browser can.
