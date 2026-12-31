# 062: The catalog: wardrobe, shoe rack and desk

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-31
**Depends on:** 053 (digital closet), 016 and 017 (uses, wardrobe), 035 (backups), 060 (what a phone is told)
**Decisions:** ADR-0034

## Why
The digital closet turned photos of clothes into a shelf you can look at. The same is worth having for shoes, which are lost among the
clothes there, and for what's on a desk: keyboards, chargers, notebooks. One catalog, three collections.

## What you get
- **Catalog**: a cabinet with a rail, a rack and a desk. Each shows what you used last, how much it holds, and **Add from photos**.
- **Shoe rack** and **Desk**: a picture per pair or thing, where it is, and when you last used it. Pick some and say you wore or used
  them today, move them, or take them off the desk. The **Wardrobe** keeps its outfits and laundry; its shelves no longer hold the shoes.
- **Add from photos** works for all three. The model on your computer names clothes and shoes. It only knows those, so a desk thing
  is cut out and you type its name; its kind follows from the name.
- **Everything has a picture**: without a photo, a drawing in the thing's own colour (31 new ones, from a laptop to a tennis racket).
- **Versions of a picture**: a thing keeps its photo, its cut-out and up to eight versions added later (a cleaner cut-out, one improved
  in another app). One is shown, everywhere, and you can choose another at any time. There's no screen for this yet: the API is ready.

## What's in a collection
It follows from the category, so nothing is stored and nothing has to be kept in step:

| Collection | Categories (with everything under them) |
|---|---|
| Shoe rack | Footwear |
| Wardrobe | the rest of Clothing |
| Desk | Computing, Chargers & cables, Audio, Stationery |

What isn't clothing can be put on the desk or kept off it by hand: `collection: desk` or `none` in its file.

## Storage
| Key in `items/<id>.yaml` | What |
|---|---|
| `collection` | `desk` or `none`, only when you said so |
| `picture` | the picture shown: the cut-out of a thing that isn't clothing, or the version you chose. Clothes keep their first cut-out in `wardrobe.picture` (053) |
| `pictures` | versions added later: `{sha, kind: cutout or improved, at}` |

## API
| Call | What |
|---|---|
| `GET /api/collections` | the three, with their size and the eight things used last |
| `GET /api/collections/{id}?period=30d` | every thing in one, in the shape the wardrobe has: uses, last used, where it is |
| `POST /api/closet/digitise?collection=` | as in 053. For `shoes` only footwear is suggested, for `desk` no name |
| `POST /api/closet/items` with `collection` | one commit. For `desk` a category left out comes from the name, and clothing is refused |
| `POST /api/collections` `{items: {id: desk, none or null}}` | says where things belong, in one commit; `was` in the answer undoes it |
| `POST /api/items/{id}/pictures` `{sha, kind, show}` | adds a version of a picture uploaded with `POST /api/photos`, and shows it unless `show` is false |
| `POST /api/items/{id}/pictures/{sha}/show` | shows another version |
| `DELETE /api/items/{id}/pictures/{sha}` | forgets an added version; the photo and the first cut-out stay. Only on the computer: the file goes for good |

`GET /api/items/{id}` gains `versions` (oldest first, one with `shown`), `cutout` (the one shown) and `in_collection`.
A phone's copy (`GET /api/changes`) gains `collection` and `picture`.

## Scenarios

### SC-062-01 Every thing is in one collection at most
Then  shoes are on the rack and not in the wardrobe, chargers and headphones are on the desk, a wallet is nowhere, and the counts agree

### SC-062-02 You can put a thing on the desk or keep it off
Then  a mug can be on the desk, a power bank can be kept off it, and clothes stay in the wardrobe whatever you say

### SC-062-03 A phone works out the same collections
Then  the phone's rule is the server's, checked on every thing in the sample home

### SC-062-04 Desk things are added in one commit, with their pictures
Then  the kind comes from the name, clothing is refused, the same thing again is spotted, a rebuild equals the snapshot, and Undo takes them back

### SC-062-05 The shoe rack only gets footwear suggested
Then  a photo that looks most like a polo is still a kind of shoe there

### SC-062-06 A picture has versions, and one is shown
Then  an added version shows everywhere, any of them can be chosen again, backups carry them all, and a new photo of a garment shows the new one

### SC-062-07 Everything has a drawing
Then  each thing in the sample home gets a fitting one, clothing never gets a gadget's, and an unknown thing gets a box

### SC-062-08 The words fit the collection
Then  it's "3 pairs, 2 without a photo", "Add 2 things", and the desk's shelves are named by their category

### SC-062-09 The cabinet, the rack and the desk, in the browser (manual)
Run by `web/e2e/catalog.spec.ts`, on desktop and phone.

## Non-goals
- Naming desk things from a photo. The model here only knows clothes; another one would be a bigger download for a word you can type.
- Collections you make yourself. Three cover what was asked, and a category can already be put on the desk thing by thing.
- A screen for picture versions: it comes with sending pictures to another app and back.
