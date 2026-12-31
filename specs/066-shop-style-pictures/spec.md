# 066: Shop-style pictures, by way of your own AI app

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-31
**Depends on:** 053 (the closet), 062 (collections and picture versions), 028 (undo)
**Decisions:** ADR-0035

## Why
A cut-out is still a photo of a crumpled shirt. AI apps can turn it into the clean, ironed picture an online shop would show, but each has its own
limits, they lose file names, and they quietly change logos and colours. In Photoroom's July 2026 test the best general models kept every product
detail in about 28 of 100 pictures. So the work isn't only making the picture. It's getting it back onto the right thing, and seeing what changed.

## What you get
**Shop-style pictures**, from the wardrobe, by way of either kind of app:

| | Gemini, ChatGPT | Claude |
|---|---|---|
| What it makes | a new photo | a drawing in SVG code: clean, ironed, seen from the front, but not a photo |
| Best for | lifelike cloth | one calm style for the whole wardrobe, sharp at any size |
| Weakest at | lettering, logos, buttons | busy prints and photo prints, which come out simpler |


1. **Choose** what to improve. Things that have an improved picture are out of the way.
2. **Take a pack** to your app: numbered pictures, and the words to paste. Share them from a phone, save them on
   a computer, or take one zip. One picture each gives the best detail; a sheet of four is the fewest steps. Claude gets up to four things in a message, with words of its own.
3. **Bring the pictures back** by choosing, dropping or pasting them, or as a zip. Any names, any order. From Claude: its SVG file, a page or a whole
   answer with the code in it, or the code pasted.
4. **Look**: yours and the new one side by side, with a note when the colour, a print or the outline has changed. Say yes to each. "Try again" copies a
   sentence for the same chat that names what went wrong.

The original always stays, and Undo brings the earlier picture back. On a thing's own page you choose which of its pictures shows.

**lastseen sends nothing itself.** No key, no account, no cost beyond the app you already use. What you attach goes to that app under its own rules.

## What goes out
| | |
|---|---|
| Format | JPEG, sRGB, quality 92, 1536 px square; a sheet is 2048 px. Every app takes it, and they shrink anything bigger |
| Background | cut away, so your room stays home, and replaced by the plain colour the garment stands out from most. A white shirt goes on blue |
| Names | `1-navy-polo-ls4b1f0c9.jpg`: the order, the name, the thing's tag |
| Never | the photo's metadata, places, prices, notes, brands |

## What Claude is asked
The words are in `drawings.py`. They came from drawing twelve real garments from freely licensed photos and mending what went wrong:

- **Measured, not guessed**: the main colours with their share, taken where no fold shades them, and the width against the height. With the photo as the judge
  where they differ, because a cut-out can hold a bit of wall.
- **One style**: front view, laid flat, light from the top left, soft folds, thin seams, fine stitching, no outlines, 900 of 1000 units, on nothing. So
  things drawn months apart fit beside each other.
- **What to look for**: neckline, sleeves, closure and number of buttons, pockets, seams, pattern counted across and down, the print at its place.
- **What to give back**: one plain SVG file, a square per thing, each with the thing's own id (`ls4b1f0c9`).

## What comes in from code
Nothing in the code is trusted. lastseen builds a new drawing from the elements and attributes that only draw. Scripts, links, pictures, fonts, animations
and every outside address are left behind, of a style sheet only plain colours and lines per class are kept, and code that copies itself without end is refused. Your browser then turns the clean drawing
into a picture, in a place where nothing runs or loads. That picture goes the same way as any other: compared, looked at, kept. It's marked **Drawing**
wherever its versions show.

## How a picture finds its thing
1. The tag in its file name, the id on its drawing, or its quarter on a sheet.
2. Else its look, compared only with what's in that pack: main colour, outline, proportions, an 8 × 8 grid of colours, and the closet's model when it's here.
3. All of a pack's pictures are placed together, each thing once before any gets a second.
4. When two are close, or a name and a look disagree, it asks.

## API
| Call | What |
|---|---|
| `GET /api/studio` | the things with a photo, their originals, and whether they're improved |
| `POST /api/studio/packs` `{items, together?, whole?, app?, run?}` | 1–10 things (4 on a sheet, 4 for `app: "claude"`) → `{id, instructions, files, zip, items}` |
| `GET /api/studio/packs?run=` | the packs made with one press, to go on after the page was closed |
| `GET /api/studio/packs/{id}/files/{n}`, `/zip` | the pictures, made when asked for |
| `POST /api/studio/drawings` `{pack, code}` | `{drawings: [{file, svg}]}`: clean, one per thing. Keeps nothing |
| `POST /api/studio/results?pack=&drawn=` (a picture or a zip) | per picture `{photo, picture, hint, how, likely: [{id, distance, changes}]}`. Writes nothing to the world |
| `POST /api/studio/accept` `{rows: [{item, photo, picture, drawn?}]}` | one commit; answers what showed `before` |
| `POST /api/studio/show` `{rows: [{item, show}]}` | choose which picture shows |

## Scenarios

### SC-066-01 A pack holds clean pictures and nothing private
Then  each file is a square JPEG without metadata, the wall behind is gone, and the words hold names and colours but no place, price, note or brand
And   making one writes nothing to the world

### SC-066-02 Each garment gets a background it stands out from
Then  a navy polo goes on white, a white tee doesn't, and a sheet of both gets one that suits both

### SC-066-03 Pictures come back to the right thing, whatever they're called
Given six garments, redrawn smooth and centred, renamed and shuffled
Then  each is nearest its own garment, with room to spare

### SC-066-04 What the AI changed is said
Then  another colour, a print that went missing or appeared, and another outline are named, and a faithful one gets no remark

### SC-066-05 A sheet comes apart in order
Then  four garments go out on one picture and four come back, each from its own quarter

### SC-066-06 Yes keeps the new pictures and the originals, in one commit
Then  the new one shows everywhere, the original is still there, choosing it again brings it back, and a backup carries both

### SC-066-07 The page places all pictures together
Then  a name counts unless the picture plainly looks like another thing, and twins are asked about

### SC-066-08 Only a clear, unremarkable match is ticked for you
Then  one with a remark, or that isn't sure, waits for your yes, and "try again" names what changed

### SC-066-09 Bad uploads are refused, and a zip is never unpacked to disk
Then  a file that isn't a picture, a zip without pictures and one with too many are refused, and one bad file in a zip doesn't stop the rest

### SC-066-10 Out and back in the browser (manual)
Run by `web/e2e/studio.spec.ts`.
On desktop and phone: choose, make a pack, bring two pictures back, look, keep, undo; no sideways scroll

### SC-066-11 Claude gets words of its own
Then  a pack for Claude holds the same clean pictures, with measured colours, proportions and an id per thing, and asks for one SVG file

### SC-066-12 Its drawings are found wherever the code is
Then  a file, a web page, a whole answer and a group instead of a square all give one drawing per thing, with the shading they share; without ids, order counts
      only when the numbers agree

### SC-066-13 Code brings in shapes and nothing else
Then  scripts, links, outside addresses and pictures are gone, code that would never finish is refused, and code that's no drawing gets a sentence
      that says what to ask Claude for

### SC-066-14 A kept drawing says it's a drawing
Then  it's a version of its own kind beside the photo and the cut-out, counts as improved, and "try again" asks for that one drawing

### SC-066-15 Claude's drawings in the browser (manual)
Run by `web/e2e/studio.spec.ts`.
On desktop and phone: a pack for Claude, its file and its pasted code become pictures on the right things

## Non-goals
- Putting drawings together into an outfit on a figure. "What to wear" and Outfits already show the picture you chose for each thing, so they show the drawings too.
  Laying them out as one look is a piece of its own.
- Calling an AI service from lastseen. It would need your key, cost money per picture and send photos by itself.
- Making the pictures on this computer. The smallest open model that edits photos well enough wants a graphics card with about 8 GB.
- Pictures of a person wearing the clothes.
- Checking a logo's lettering. lastseen can't read it; you can.
