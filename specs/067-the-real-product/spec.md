# 067: The real product behind a thing

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-31
**Depends on:** 039 (purchase details), 061 and 064 (the phone app), 066 (packs for your own AI app)
**Decisions:** ADR-0038

## Why
You know you own white sneakers. You don't know which ones when a friend asks, or when they wear out. The brand, the model, the code on the label
and the shop's page answer both, and they also tell an AI app what it's looking at.

## What you get
- **Product details** on every thing: brand, model, product code (the barcode's number or the style code on the label) and up to six shop links.
  Type them while you add it, on the web, from photos or on the phone, or any time later.
- **Scan the barcode** with the phone's camera, or from a photo in browsers that can read one. A code you already have says so on the phone.
- **Buy again** opens the shop's page. **Share** hands a friend the name, the brand and the link: never where it is or what you paid.
  Something that's running low links to its shop under Organise.
- **Find it in shops**: search the web yourself, or let your own AI app look. lastseen writes the words, you paste its answer back, look at
  each page, and keep what's right.
- **Include product details**, off until you tick it, when a pack goes out: the AI app then knows it's a Samba and not just a white shoe.

lastseen itself still talks to nobody.

## What the words ask
The search words come with one message for up to ten things. They ask the AI app to look at the photo first (logo, label, stitching, sole), to search
the web, to prefer the brand's own page and then a shop that has it, to say `same` only when it can see that it's this product, `similar` when it isn't sure or
the thing isn't sold any more, and `none` rather than a guess, and to give only addresses it opened. The answer is a short list in a fixed form, one line of JSON per thing, with the
thing's own id (`ls4b1f0c9`).

## What comes back is a proposal
- Any answer with that list in it is read: a whole message, a code block, one object per line.
- An AI app can make addresses up. Nothing is ticked for you, each one has **Open**, and a similar one says so wherever it shows.
- Brand, model and code from an answer only fill what's empty. Your words stay.
- A link is an ordinary web address: `http(s)`, a public name, no password in it, no address of a machine at home. What shops add to follow you
  (`utm_…`, `gclid`, `fbclid` and the like) is taken off.

## Data
`product` on an item, left out while empty: `{code, links: [{url, title, similar}]}`. Brand and model stay where they were.

## API
| Call | What |
|---|---|
| `POST /api/items`, `PATCH /api/items/{id}`, rows of `POST /api/closet/items` | take `product` (and the rows `brand` and `model`) |
| `POST /api/studio/packs` `{…, details?}` | with `details`, the words name brand, model, material, code and the shop's page |
| `POST /api/products/words` `{items, details?}` | the words that ask an AI app to search. Changes nothing |
| `POST /api/products/read` `{items, text}` | `{found: [{item, name, similar, link, brand, model, code}], missing, refused}`. Changes nothing |
| `POST /api/products/accept` `{rows}` | one commit; answers what each held `before` |

## Scenarios

### SC-067-01 Product details are kept with a thing
Then  a code and links can be given when adding, from photos too, and changed or taken away later, and rebuild gives the same

### SC-067-02 Only ordinary shop addresses are kept
Then  other schemes, passwords, numbers and home names are refused with a sentence, tracking is taken off, the same page isn't kept twice,
      and the web and phone read an address the same way as the computer

### SC-067-03 A code finds its thing
Then  searching for the product code finds it

### SC-067-04 A pack names the product only when you tick it
Then  without `details` no brand, model, code or link is in the words, for either kind of app; with it they are, and still no place, price or note

### SC-067-05 The search words say what to look for and how to answer
Then  they name each thing by its id, ask for `none` rather than a guess, and hold no place, price or note

### SC-067-06 An answer is read whatever surrounds it
Then  a message, a code block, one list and one object per line give the same finds; an unknown id, a bad address and `none` are left out and said

### SC-067-07 Keeping finds fills only what's empty
Then  links are added in one commit, your own brand stays, an empty one is filled, and putting `before` back undoes it

### SC-067-08 Product details in the browser (manual)
Run by `web/e2e/products.spec.ts`.
On desktop and phone: add a thing with a link, buy again and share, tick the details in a pack, paste an answer, keep a find, undo

### SC-067-09 Product details on the phone app
Then  they can be given while adding and changed later without a network, reach the computer once, and an older computer is never sent them

### SC-067-10 What you share holds nothing private
Then  the text has the name, brand, model, colour, code and link, and no place, price, note or serial number

### SC-067-11 Something running low links to its shop
Then  the reminder carries the link of the same product when there is one

## Non-goals
- Looking products up by itself. A lookup service wants a key or an account, and would learn what you own.
- Prices. They're old the next day; the shop's page has today's.
- Checking that a page still exists: lastseen opens no addresses.
- Making packs on the phone app. Open lastseen in the phone's browser for that, as before.
