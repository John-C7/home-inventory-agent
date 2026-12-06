# 001: Plan

## Components
- `backend/lastseen/taxonomy.py`: default taxonomy and `suggest()` (keyword phrases: 1 word 0.6, 2 words 0.8, 3+ 1.0; fuzzy single word 0.5; category name 0.55; +0.05 per extra hit).
- `backend/lastseen/service.py`: `create_/update_/delete_category`, `category_tree`, `effective`, `create_/update_/archive_item`, `list_items`.
- World repo files: `categories.yaml`, `items/<id>.yaml` (key order `ITEM_KEYS`).
- API: `/api/categories*`, `/api/items*` in `api.py`.

## Risks
- Keyword collisions ("watch" vs "apple watch"): longer phrases win by design. Add a test for every collision you find.
- Renaming a category doesn't change its id. Ids are forever, so choose them carefully.
