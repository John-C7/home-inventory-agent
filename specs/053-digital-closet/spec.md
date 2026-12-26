# 053: A digital closet, and a lighter app

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-27
**Depends on:** 003 (photos), 017 and 032 (wardrobe), 027 (design system), 028 (undo), 035 (backups)
**Decisions:** ADR-0025

## Why
The wardrobe knew what you own but showed it as a list of names. A closet is something you look at. Phones and closet apps
already turn photos of clothes into clean pictures; this does it on your own computer, and shows the result as shelves you
take in at a glance. It has to stay smooth on a computer without a graphics card, so the app also loses the effects that
cost paint time and said nothing.

## What you get
**Add from photos** (Wardrobe): pick many photos at once. For each, lastseen cuts the garment out of its background, says
what it is ("Navy polo", Tops, navy), and shows it next to the fields so you can correct it. One press adds them all in one
commit, with Undo.

- **Pictures from elsewhere work.** Google Photos' Wardrobe has no export and no interface for other apps, but you can share
  or save its pictures one by one. Those, screenshots and shop pictures go in the same way. A picture that arrives already
  cut out keeps its own outline.
- **What's here already is spotted**: the same photo, the same picture saved again, or a garment that looks the same. Each
  is left out unless you say it's another one, or that it's a better picture.
- **Every garment has a tag**, seven characters like git's short ids (`4b1f0c9`). It's made from the item's id, so it never
  changes, and typing it in the search box finds the garment.

**The closet**: a shelf per category, top to toe. A plate per garment: its picture, its name, its tag, and "needs a wash"
only when it does. No picture yet? It's drawn in its own colour. One outfit to wear today, laid out, with **Show another**.
Numbers live on the Stats tab.

**The AI runs here.** Two small models on this computer's processor: U²-Netp finds the garment, Marqo FashionSigLIP says what
it is. `make models` downloads them once (66 MB). No photo is ever sent anywhere. Without them, photos on a plain background are
still cut out, and you type the words.

**A lighter app**: no blur behind the bars, no fades, slides or shimmer, no zoom glide on the map, small shadows, and each
page's code loads when you open it. The map, the lost layer and labels work as before.

**A garment's own page** shows its cut-out and tag, and a photo added there is cut out the same way.

## Storage
| What | Where |
|---|---|
| The garment | `items/<id>.yaml`, a git blob like every item; `photo` and `wardrobe.picture` are sha256 names |
| The photo and the cut-out | `data/blobs/<2>/<sha>.jpg` and `.webp`, outside git, no metadata, in backups |
| The models | `data/models/`, outside git and backups, checked against a sha256 when downloaded |
| The words' vectors | `backend/lastseen/closet_labels.npy`, worked out once from `closet_labels.json` with the same model |

## API
| Call | What |
|---|---|
| `POST /api/closet/digitise` (one file) | keeps the photo and cut-out, answers `{photo, picture, how: own\|ai\|plain\|none, suggestion: {name, category, color, tags, sure}, garment, ai, same}`. Writes nothing to the world |
| `POST /api/closet/items` `{items: [{name, category, color, tags, photo, picture}], location?}` | 201, one `item: add` commit. 422 for an empty name, a category outside Clothing, or an unknown photo |
| `GET /api/closet/tag/{tag}` | the garment, from 4 or more characters; 404 none, 409 `ambiguous_tag` |
| `GET /api/closet/status` | whether the models are here, and what to run if not |

## Scenarios

### SC-053-01 A garment on a plain background is cut out without any model
Given a drawn shirt on a lit, slightly noisy wall
Then  the cut-out overlaps the true shape by at least 90%, its corners are transparent, and it's centred on a 480 px square

### SC-053-02 A busy background isn't guessed at
Given a chequered bedspread and no models
Then  there's no cut-out, `how` is `none`, and the photo is kept

### SC-053-03 A picture that's already cut out keeps its outline
Then  `how` is `own`, no separate photo is kept, and the shape is unchanged

### SC-053-04 The main colour gets a plain word
Then  navy, red, white, black, olive and light blue cloth are named so, with a shadow across them too

### SC-053-05 Digitising writes nothing to the world
Then  HEAD doesn't move, and a photo's GPS and camera are in neither stored file

### SC-053-06 Many garments are one commit, and Undo takes them back
Then  3 rows make one `item: add 3 items` commit with a line each, `photo` and `wardrobe.picture` are in the files, and undoing it archives all three
And   an empty name, a category outside Clothing, or an unknown picture is refused and nothing is written

### SC-053-07 A garment that's here already is spotted
Then  the same photo, and the same garment saved again smaller, name the garment; a different one doesn't

### SC-053-08 A tag finds its garment
Then  the tag is 7 hex digits, the same after a rename, and 4 characters are enough; too few, none and several are told apart

### SC-053-09 Backups carry the pictures
Then  an export and a restore bring back the photo and the cut-out byte for byte, a rebuild equals the snapshot, and the orphan scan leaves them alone

### SC-053-10 The models are optional and checked
Then  without them the status says what to run, a download with another sha256 is thrown away, and a good one is used

### SC-053-11 The labels fit the vectors
Then  there's a vector per word, every category exists inside Clothing, and a picture that is a polo is called one

### SC-053-12 The closet groups, filters and finds
Then  shelves go top to toe, a big closet draws its first plates before the rest, a chip shows one shelf or what needs a wash, and the search box takes a name, a colour or a tag

### SC-053-13 Every garment has a drawing
Then  names in the sample home and common Indian and Western clothes each get a fitting one, and an unknown one gets a hanger

### SC-053-14 Colours are the same words on both sides
Then  the web's colour table is the server's

### SC-053-15 Nothing moves that needn't
Then  the styles hold no blur, no transition and no animation but the saving spinner

### SC-053-16 Add from photos, in the browser (manual)
Run by `web/e2e/closet.spec.ts`.
On desktop and phone: two photos in, names checked, added, seen on the shelf, found by tag, and undone; no sideways scroll

## Non-goals
- A connection to a Google account. It would send this app outside your computer, and Google's interface doesn't offer the Wardrobe.
- Trying clothes on, or dressing a picture of you.
- Finding several garments in one photo of a worn outfit.
