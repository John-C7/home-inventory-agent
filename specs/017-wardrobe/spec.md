# 017: Wardrobe: what you own, how often you wear it, outfits and laundry

**Repo:** lastseen   **Status:** done (iteration 2). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 001 (items, categories), 016 (uses)

## Why
Clothes are the things you own the most of and track the least. The wardrobe answers:
- What do I own?
- What do I actually wear this week or month, and at what cost per wear?
- What haven't I worn in two months?
- What's clean enough to wear today?

## Model
- **A garment** is any item in the `clothing` category tree. The default subcategories are:

  | Category | Keywords (examples) |
  |---|---|
  | Tops | tee, t-shirt, shirt, polo, hoodie, jumper, kurta… |
  | Bottoms | jeans, chinos, trousers, joggers, skirt… |
  | Outerwear | jacket, coat, blazer, parka… |
  | Footwear | shoes, sneakers, trainers, boots… |
  | Hats, scarves & gloves | |

- **Two category behaviours, inherited down the tree** (the nearest ancestor that sets one wins):
  - `slot`: top, bottom, outer, shoes or extra. Used for outfit suggestions.
  - `wash_after_wears`: 0 means never (shoes, watches). Tops 1, bottoms 4, outerwear 12, hats 8.
- **Optional item fields** (for any item, not just clothes), left out of the YAML while empty:
  - `purchase: {price, currency (3 letters, default EUR), date (YYYY-MM-DD)}`
  - `wardrobe: {size, material, seasons ⊂ spring/summer/autumn/winter, occasions (free text, lower-cased, ≤ 6)}`
- **Wearing is a use** (016), with `source: "worn"` or `"outfit"`, so wear counts, streaks and cost per wear come from one log.
- **Outfits** live in `outfits.yaml`: `{id, name, items (1–12), occasion, seasons, notes, created_at, archived}`. Archiving keeps the record, so old uses still resolve their outfit.
- **Laundry** lives in `laundry/YYYY/MM/DD.jsonl`: `{"id":"w_…","item","washed_at","recorded_at"}`.
  - "Wears since wash" counts the uses after the last wash.
  - The state is `clean` (0 wears), `worn` (below the limit), `needs_wash` (at or over it), or `n/a` (limit 0).
- **Season** follows the meteorological northern-hemisphere calendar (Sep–Nov is autumn).

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/wardrobe?period=30d&date=` | – | `{season, garments:[{item, slot, wardrobe, purchase, wears_period, wears_total, last_worn, days_since_worn, cost_per_wear, laundry}], totals:{garments, worn_in_period, rotation, wears_period, value:{EUR: …}}, by_category, most_worn, not_worn, laundry:{needs_wash, worn}, outfits}` | 422 period |
| GET | `/api/wardrobe/suggest?occasion=&date=&n=3` | – | `{season, occasion, suggestions:[{kind: saved\|new, outfit, items, reason}]}` | |
| POST | `/api/wardrobe/wear` | `{items[], worn_at?}` | 201 (one commit `wore: …`) | as 016 |
| POST | `/api/laundry` | `{items[], washed_at?}` | 201 (one commit `washed: …`) | 404, 422 |
| GET/POST | `/api/outfits` | `{name, items, occasion?, seasons?, notes?}` | 200 list / 201 (`outfit: add Office blue (5 items)`) | 404 item, 422 |
| PATCH/DELETE | `/api/outfits/{id}` | | 200 / 204 (archive) | 404 |
| POST | `/api/outfits/{id}/wear` | `{worn_at?}` | 201: a use per live item, **one commit** `wore: Office blue (5 items)` | 404, 409 `outfit_empty` |

- **Value** is summed per currency and never converted, the same rule as docpilot.
- **Rotation** is the share of garments worn in the period.

### Suggestions (deterministic)
1. **Saved outfits first:** every piece is clean (not `needs_wash`) and in season, the outfit's seasons (if any) include today's, and its occasion matches (if asked). The reason says when it was last worn.
2. **Then new combinations:**
   - Take clean, in-season pieces, least recently worn first.
   - Each combination is a top + a bottom (required) + shoes, plus outerwear in autumn and winter.
   - Pieces with occasions must share at least one with the rest (no blazer with joggers).
   - A piece is used at most once across the suggestions.

## Scenarios

### SC-017-01 Clothes land in Clothing subcategories
Then  "White tee", "Grey hoodie" and "Black t-shirt" suggest Tops, "Blue jeans" Bottoms, "Rain jacket" Outerwear, "White sneakers" Footwear and "Wool beanie" Hats, scarves & gloves, and `garment: true`

### SC-017-02 Wardrobe and purchase fields
Then  seasons are normalised and ordered, the currency is upper-cased, the price parsed, and items without these fields have no such keys in their YAML
And   an unknown season, a non-numeric price, a 4-letter currency, or a date that isn't YYYY-MM-DD are rejected

### SC-017-03 Outfits are commits
Then  creating one writes outfits.yaml in one commit "outfit: add Office blue (3 items)"
And   no items, unknown items or an empty name are rejected, and archiving keeps the record

### SC-017-04 Wearing an outfit logs every piece in one commit
Then  3 uses with source `outfit` and the outfit id, in one commit "wore: Office blue (3 items)", and the outfit's wear count becomes 1
And   the API wears a saved outfit (201), 404s an unknown one, washes, and answers suggestions for an occasion

### SC-017-05 Laundry states
Given a tee, jeans and sneakers worn 2 days ago
Then  the tee needs a wash (limit 1), the jeans are worn (1 of 4), and the sneakers are n/a
And   after washing the tee, it's clean, with commit "washed: White tee"

### SC-017-06 The wardrobe read model
Given the sample home (15 garments)
Then  rotation is between 0 and 1, value is {EUR: 1089} unconverted, cost per wear = price / total wears, most worn is sorted, and categories add up to 15

### SC-017-07 Not worn lists forgotten clothes
Then  the Wool beanie and the Linen shirt (never worn) are listed, and the Black t-shirt (worn weekly) isn't

### SC-017-08 Category behaviour is editable and inherited
Then  clothing = 2, but tops keep 1. Clearing tops inherits 2. Negative, fractional or unknown slots are rejected

### SC-017-09 Suggestions are clean, in season and complete
Given it's autumn, a summer-only linen shirt, a hoodie that needs a wash, and joggers (sport) with a blazer (work)
Then  neither the linen shirt nor the hoodie is suggested, every new suggestion has a top and a bottom, sport and work pieces never mix, the first is tee + jeans + sneakers (+ outer), and the result is deterministic
And   in the sample home, saved suggestions come before new ones

### SC-017-10 Rebuild keeps outfits and laundry
Then  `World.rebuild()` reproduces the snapshot, with laundry and outfits non-empty

### SC-017-11 Wardrobe page (manual)
- Tiles show rotation, wears, "need a wash" and the value.
- Garments are grouped top to toe, each with a colour swatch, wears in 30 days, when last worn, cost per wear and a laundry pill.
- Select several, then "Wore today", "Washed" or "Save as outfit".
- The "What to wear" panel filters by occasion and wears a suggestion in one click.
- The Outfits, Laundry and Stats tabs work, and it all works at 375 px.

## Non-goals
- Photos of outfits, and colour matching or style advice.
- Sizes across brands, and shopping recommendations.
- Southern-hemisphere seasons (configurable later).
