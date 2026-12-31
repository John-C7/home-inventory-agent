# Specs

Every feature starts here as a short spec with numbered scenarios, and each scenario has a test, unless it is tagged *(manual)*. What comes next is in the [roadmap](../docs/roadmap.md).

✅ built · 🗺️ planned · 🗄️ retired

| | Spec | In short |
|---|---|---|
| ✅ | [001 Things and categories](001-catalogue-categories/spec.md) | Brand, model, tags and price, in a three-level tree of categories |
| ✅ | [002 Places](002-locations/spec.md) | Home, room, furniture, shelf, and places away such as a bag or the office |
| ✅ | [003 Sightings and history](003-sightings-git-history/spec.md) | Every change is one git commit; the database can be rebuilt from it |
| ✅ | [004 Search](004-search/spec.md) | Understands typos, sentences, brands and places, and answers in one line |
| ✅ | [005 Likely now](005-locator-v1/spec.md) | Where a thing probably is, and the best order to look in |
| ✅ | [006 Dashboard](006-dashboard/spec.md) | The web app |
| ✅ | [014 Floor plan](014-floor-plan-3d/spec.md) | Rooms and furniture on a plan that shows where a thing may be |
| 🗄️ | [015 Photo map](015-photo-map/spec.md) | Retired in 048 |
| ✅ | [016 What you use](016-usage-tracker/spec.md) | Uses, streaks, cost per use, and things left idle |
| ✅ | [017 Wardrobe](017-wardrobe/spec.md) | Wears, outfits, laundry and what to wear |
| ✅ | [018 Lists](018-checklists/spec.md) | Packing lists that know where each thing is |
| 🗄️ | [019 Map quality](019-map-quality/spec.md) | Retired in 048 |
| ✅ | [020 Commit history](020-commit-history/spec.md) | Filter by thing, place, kind and day, or go back in time |
| ✅ | [021 Events](021-events/spec.md) | A trip that moves many things is one commit |
| 🗄️ | [022 Map structure](022-map-structure/spec.md) | Retired in 048 |
| ✅ | [023 A place, opened](023-place-view/spec.md) | Its shelves, what is on each, and one-tap checks |
| 🗺️ | [024 Google Timeline](024-google-timeline/spec.md) | Suggest events from a Timeline export |
| 🗺️ | [025 Google Calendar](025-google-calendar/spec.md) | Send events to a calendar of their own |
| 🗺️ | [026 Phone and assistants](026-phone-and-assistants/spec.md) | The plan that 052, 054 and 061 grew from |
| ✅ | [027 Design system](027-design-system-shell/spec.md) | One set of components, light and dark, on every page |
| ✅ | [028 Undo and diary](028-undo-and-diary/spec.md) | Take back any everyday change for a day; read history as sentences |
| ✅ | [029 Fast logging](029-fast-logging-editing/spec.md) | Log a thing in three taps, or type it |
| ✅ | [030 Better answers](030-find-and-answer/spec.md) | Checks, wears and uses all count towards the answer |
| ✅ | [031 Map on a phone](031-map-and-places/spec.md) | Pinch to zoom, and confirm a whole place at once |
| ✅ | [032 Routines](032-routines-lists-wardrobe/spec.md) | Choose what goes with you before a routine moves anything |
| ✅ | [033 Lost mode](033-lost-mode/spec.md) | A guided search that learns from every "not here" |
| ✅ | [034 Homes and loans](034-homes-and-loans/spec.md) | Where a thing lives, and who has borrowed it |
| ✅ | [035 Add many, import, export](035-bulk-add-import-export/spec.md) | Type a list or import a CSV; export everything |
| ✅ | [037 QR labels](037-qr-labels/spec.md) | Stickers for boxes and places |
| ✅ | [039 Contents report](039-contents-report/spec.md) | What you own and paid, by room, on any past day |
| ✅ | [040 Hardening](040-hardening/spec.md) | Twenty fixes so that no change is lost |
| ✅ | [041 Draw the plan](041-plan-drawing-templates/spec.md) | Drag rooms and furniture, or start from a template |
| ✅ | [043 Drag things](043-plan-drag-and-heat/spec.md) | Move things on the plan, and see where lost things turned up |
| ✅ | [046 Assistant pack](046-assistant-pack/spec.md) | One file that lets the AI chat on your phone answer for lastseen |
| ✅ | [047 Get started](047-get-started/spec.md) | A guided first run, or a sample home to explore |
| ✅ | [048 One map](048-retire-3d-and-photo-map/spec.md) | The 3D view and the photo map are gone |
| ✅ | [049 Git-first history](049-git-first-history/spec.md) | History as a git log, with every commit open to read |
| ✅ | [050 Compact and fast](050-log-compaction-and-hot-cache/spec.md) | Packs old history without losing any, and caches the rest |
| ✅ | [051 Boxes, stock and reminders](051-inventory-containers-and-reminders/spec.md) | Moving a box moves what is in it; warranties and low stock |
| ✅ | [052 AI agents](052-agent-mcp-and-bridge/spec.md) | An MCP server that shows each change before it is made |
| ✅ | [053 Digital closet](053-digital-closet/spec.md) | Garments cut out of photos and named, on your own computer |
| ✅ | [054 In your phone's browser](054-phone-app/spec.md) | Pair a phone by code over your own Tailscale network |
| ✅ | [055 One path for every save](055-one-save-gate/spec.md) | The web, the agent and the command line can save together |
| ✅ | [056 Safe photos and settings](056-safe-photo-and-settings/spec.md) | An interrupted write loses nothing |
| ✅ | [057 Background jobs](057-job-runner/spec.md) | Slow work runs one at a time, away from saving |
| ✅ | [058 Nightly backup](058-nightly-backup/spec.md) | Encrypted, and tested by restoring it once a week |
| ✅ | [059 A key for each device](059-a-key-per-device/spec.md) | A change carries the name of the device that made it |
| ✅ | [060 Safe retries](060-safe-retries-and-changes/spec.md) | A change sent twice is saved once |
| ✅ | [061 Phone app](061-the-phone-app/spec.md) | React Native, for Android and iPhone |
| ✅ | [062 Catalog](062-collections/spec.md) | Wardrobe, shoe rack and desk, each filled from photos |
| ✅ | [063 A new look](063-new-look/spec.md) | A picture wherever a thing is shown |
| ✅ | [064 Phone app on its own](064-the-phone-on-its-own/spec.md) | Works with no computer and no internet, and syncs later |
| ✅ | [065 Several homes on a server](065-hosted/spec.md) | Ready to host, by invitation; nothing is online yet |
| ✅ | [066 Shop-style pictures](066-shop-style-pictures/spec.md) | Clean pictures made by your own AI app; the original is kept |
| ✅ | [067 The real product](067-the-real-product/spec.md) | Product details, shop links, buy again and share |

Specs 007 to 013 (mostly about recognising things in photos) are ideas in [PROMPTS-perception.md](../PROMPTS-perception.md).
