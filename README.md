# lastseen

**Where did I last see it?** A memory for your things: where they are, where they've been, what you use and wear, the trips that move them ("Office by car", "Gym"), and a floor plan of your home. Every change is a commit in a private git repo, so each item has a version history, and each trip is one commit with a blob per object.

After a week of use, lastseen knows your habits too (gym on Mon, Wed and Fri; the water bottle lands by the kettle when you're back) and writes everything into **one file for the AI chat on your phone**, so "where's my water bottle?" gets answered without lastseen running. What you tell the assistant comes back as a journal you import.

```
$ curl -s 'localhost:8000/api/search?q=Steve%20madden%20watch' | jq -r '.results[0].answer'
Location: Top shelf of the desk, Room 1 · Last seen: Tue 29 Sep 2026, 21:40 · Version 0e0abd6
```

![Find: "water bottle" answered with the place, when it was last seen, where it was before and where it probably is now](docs/screenshots/find-sample-home.png)

## What's in it

| | Spec | What it does |
|---|---|---|
| ✅ | [001 Catalogue & categories](specs/001-catalogue-categories/spec.md) | Items with brand, model, aliases, tags, price. A three-level taxonomy that gives items behaviour. Category suggestions as you type |
| ✅ | [002 Locations](specs/002-locations/spec.md) | Home → room → zone → spot, plus "away" places (bag, car, office). *Top shelf of the desk, Room 1* |
| ✅ | [003 Sightings & git history](specs/003-sightings-git-history/spec.md) | Every change is one commit in `data/world`. Versions carry commit + blob ids and diffs. The SQLite projection rebuilds from git |
| ✅ | [004 Search](specs/004-search/spec.md) | Typos, sentences, brands, aliases, categories and places. One-line answers |
| ✅ | [005 Locator v1](specs/005-locator-v1/spec.md) | "Likely now" probabilities from recency, habits and "checked, not there", plus the best order to look in |
| ✅ | [006 Dashboard](specs/006-dashboard/spec.md) | React: Find, Items, Places, Categories, Organise, History |
| ✅ | [014 Floor plan](specs/014-floor-plan-3d/spec.md) | Draw rooms and furniture as boxes (or keep the suggested layout). The plan glows where the item probably is |
| 🗄️ | [015 Photo map](specs/015-photo-map/spec.md) | Retired in 048: photos of a room → a 3D point cloud and a bird's-eye image under the plan |
| ✅ | [016 Usage tracker](specs/016-usage-tracker/spec.md) | Tap or type what you used today ("used watch and airpods", "keys in the key bowl"). Week/month views, streaks, cost per use, idle things |
| ✅ | [017 Wardrobe](specs/017-wardrobe/spec.md) | Clothes by category, wears per week/month, cost per wear, outfits, laundry state, "what to wear" suggestions |
| ✅ | [018 Checklists](specs/018-checklists/spec.md) | "Leaving the house", "Travel": each row shows where the thing is now; packing records one sighting |
| 🗄️ | [019 Map quality](specs/019-map-quality/spec.md) | Retired in 048. Was: fixes for the photo-map distortion: depth edges dropped, a dense bird's-eye floor, headings straightened to the walls, photos that move with their room, a 3D cut height |
| ✅ | [020 Commit history](specs/020-commit-history/spec.md) | Structured commits (`Kind:` / `Event:` / `Items:` trailers), filters by item, place, kind and day, per-object changes with blob ids, time travel, an activity strip |
| ✅ | [021 Events](specs/021-events/spec.md) | One moment that moves many things is one commit: typed ("going to the gym"), entered, from a photo, or a routine. "Bring back" undoes the trip |
| 🗄️ | [022 Map structure](specs/022-map-structure/spec.md) | Retired in 048. Was: the photo map drawn as a map: walls as lines, the floor seen as a tint, no wall chunks posing as furniture, "Snap to the walls", a depth preview per photo, iPhone HEIC photos |
| ✅ | [023 Place view](specs/023-place-view/spec.md) | Click the Desk (on the plan, in Places or an answer) to see it: shelves top to bottom with their items, what's probably there, recent changes, one-tap Still here / Not here / Move |
| ✅ | [027 Design system and shell](specs/027-design-system-shell/spec.md) | One set of components and colour tokens, light and dark. On a phone, a bottom bar (**Find · Today · Log · Map · More**) with a big **Log** button; on a computer, a grouped menu. Ctrl/⌘ K opens a command palette, `/` finds, `L` logs, `?` lists the shortcuts. Every save says what it did with **Undo**, and every failed load says why with **Try again**. Settings: theme and *Show git details* |
| ✅ | [028 Undo and diary](specs/028-undo-and-diary/spec.md) | Every everyday write (a sighting, a check, a pack, a trip, a wear, a wash) can be undone for a day: a new commit appends a retraction, nothing is deleted ([ADR-0013](docs/adr/0013-append-only-retraction-of-sightings-checks-events.md)). History reads as sentences ("You saw Water bottle in your bag"), with what changed in words |
| ✅ | [029 Fast logging and editing](specs/029-fast-logging-editing/spec.md) | Log a thing in three taps: every place picker types to filter and suggests the thing's likely places and the ones you used last. Or type it ("glasses on the sofa"). **Add an item** can say where it is now (one commit), the quick log lets you pick "Car key fob" over "House keys", and you fix a name, brand or photo where you see it |
| ✅ | [030 Find tells the truth](specs/030-find-and-answer/spec.md) | A "not there" changes the answer on every screen, and a wear or a use counts as seeing it. "Things in the bag" answers with the bag. Weak matches are cut, so "where are my keys" shows keys. Pin the things you look for daily; Find's landing shows recent things and searches |
| ✅ | [031 Map and places on a phone](specs/031-map-and-places/spec.md) | Pinch or Ctrl/⌘-scroll zooms the plan. A place opens in a sheet that Back closes, with one-line rows and **All still here** / **Confirm all**. Move furniture to another room or delete a place from the app. The layout editor has 8 handles, numbers and undo |
| ✅ | [032 Routines, lists and wardrobe](specs/032-routines-lists-wardrobe/spec.md) | A routine opens a sheet before it moves anything: untick what stays home, and "Not coming with you" warns about the keys you usually take. Today shows *Usually now* and an **Out** card with **Back home**. Lists pack only what you ticked and can unpack. The wardrobe and categories work on a phone |
| ✅ | [033 Lost mode](specs/033-lost-mode/spec.md) | "Help me find it" walks you through the search: look here first, **Not here** re-ranks at once, **Found it here** logs it and ends the search in one commit. Places you ruled out go last, "places like it" when the list runs out, and lastseen learns how long each place takes to search ([ADR-0014](docs/adr/0014-search-sessions-live-in-the-address-until-they-end.md)) |
| ✅ | [034 Homes and loans](specs/034-homes-and-loans/spec.md) | Say where a thing lives; Organise lists what's out of place and **Put everything back** is one commit. Lend a thing ("lent the drill to sam till friday") or say you borrowed one: Today shows what's out on loan, overdue first, with **Got it back** and a reminder to copy ([ADR-0015](docs/adr/0015-a-loan-is-a-sighting-at-a-person-plus-a-loan-record.md)) |
| ✅ | [035 Bulk add, import and export](specs/035-bulk-add-import-export/spec.md) | **Add many**: type or dictate "drill, spirit level, two extension leads", say where they all are, check the preview and add them in one commit, with Undo. Import a CSV (lastseen's own or a Homebox export), export one, and `make export` / `make restore` a self-checked backup with your history and photos ([ADR-0016](docs/adr/0016-a-portable-export-and-a-restore-drill.md)) |
| ✅ | [040 Hardening](specs/040-hardening/spec.md) | Twenty fixes (B-01 to B-20) so lastseen never quietly loses the truth: two fast taps can't undo each other, bad input gets a clear sentence instead of a crash, a half-finished save is set aside on start ([ADR-0011](docs/adr/0011-recover-an-interrupted-save-by-setting-it-aside.md)), other web pages can't read or write your home ([ADR-0012](docs/adr/0012-local-only-host-check-and-a-write-header.md)), non-Latin names get real ids, and the plan stops stacking rooms on each other |
| ✅ | [046 The assistant pack](specs/046-assistant-pack/spec.md) | lastseen finds your habits (your week, what each outing takes, where things usually are and land after trips, what moves together) and writes them, with where everything is now, as **LASTSEEN.md**: one file for the AI chat on your phone (Claude, Gemini, ChatGPT) with instructions for the assistant. It keeps a journal of what you tell it ("- 2026-10-04 08:10 · put water bottle in the car"), which you import back as changes marked *from your assistant* ([ADR-0019](docs/adr/0019-an-assistant-pack-and-a-journal-back.md)) |
| ✅ | [047 Get started](specs/047-get-started/spec.md) | A first open walks you through rooms, furniture, the places you go, your things (each placed where it is now) and your routines, saving as it goes. Or explore a sample home with four weeks of a steady week, and later start your own: the sample is set aside, never deleted |
| ✅ | [049 Git-first history](specs/049-git-first-history/spec.md) | History opens as a **git log** again: a commit graph, hashes, git's subjects and their trailers, and each commit opened as `git show` (message, trailers, every file's blobs and diff); **Diary** keeps the sentences. Every outing on Events shows **what happened in git**. New commits carry `Places:`, `When:`, `Routine:` and `Returns:` trailers, the commit index knows when each change happened (weekday, hour), and `lastseen log` writes the whole history as JSON lines for pattern mining |
| ✅ | [048 Retire the 3D view and photo map](specs/048-retire-3d-and-photo-map/spec.md) | The map is the 2D plan only. The 3D view, the photo map, the depth model and three.js are gone; older photo-map history stays readable ([ADR-0018](docs/adr/0018-retire-the-3d-view-and-the-photo-map.md)) |
| ✅ | [050 Log compaction & hot cache](specs/050-log-compaction-and-hot-cache/spec.md) | Lossless git packfile compaction + changed-paths commit-graph (`lastseen compact`, `POST /api/storage/compact`), HEAD-keyed hot state & query LRU cache (`WorldCache`), and hot items (`GET /api/items/hot`) ([ADR-0020](docs/adr/0020-packfile-compaction-and-head-keyed-hot-cache.md)) |
| ✅ | [051 Inventory containers & reminders](specs/051-inventory-containers-and-reminders/spec.md) | Containers (`is_container`, `container`, moving a box moves its contents in one undoable commit), stock quantities (`POST /api/items/{id}/stock`), serial/warranty tracking, and proactive reminders (`GET /api/reminders`) ([ADR-0021](docs/adr/0021-containers-and-inventory-metadata.md)) |
| ✅ | [052 AI Agent MCP & HTTP bridge](specs/052-agent-mcp-and-bridge/spec.md) | Local stdio MCP server (`lastseen mcp` / `lastseen-mcp`) + HTTP Agent API (`/api/agent/tools`, `/api/agent/briefing`, `/api/agent/call`) with two-step preview→apply commits (`Via: mcp` / `Via: agent`) ([ADR-0010](docs/adr/0010-phone-and-assistants-through-local-mcp-and-a-tailnet-pwa.md)) |
| ✅ | [041 Draw and templates](specs/041-plan-drawing-templates/spec.md) | **Add to plan**: drag a room or a piece of furniture onto the map; it snaps to walls and shows its size as you go. Or press a template (a study desk with its shelves, a kitchen, a whole flat on an empty plan). Each is one commit with Undo ([ADR-0022](docs/adr/0022-undoing-a-batch-of-places.md)) |
| ✅ | [043 Drag and lost heat](specs/043-plan-drag-and-heat/spec.md) | **Move things**: tap furniture on the map, then drag a thing to its new room, furniture or shelf, with Undo (or pick the place from a list). **Lost and found** colours the plan by your finished searches: where things turned up, and where you looked in vain |
| ✅ | [039 Contents report](specs/039-contents-report/spec.md) | **Contents report** adds up what you own and what you paid, by room or category, with serials, warranties and receipt photos, today or as it was on any past day (read from that day's commit). Print it, save it as PDF or CSV, or run `lastseen report` ([ADR-0023](docs/adr/0023-a-report-as-of-a-day-reads-git.md)) |
| ✅ | [037 QR labels](specs/037-qr-labels/spec.md) | **Labels** prints QR stickers for boxes and places on common A4 sheets; your phone's camera opens the page of the box or shelf. The codes are drawn in the browser with no library, and hold only an address and an id ([ADR-0024](docs/adr/0024-qr-labels-hold-an-address-and-an-id.md)) |
| ✅ | [053 Digital closet](specs/053-digital-closet/spec.md) | **Add from photos**: small models on your own computer cut each garment out, name it and spot the ones you already have. The wardrobe is a drawer of clean pictures by shelf, each with a short tag. The app lost its blur, fades and glides, and loads pages as you open them ([ADR-0025](docs/adr/0025-the-closets-ai-runs-on-this-computer.md)) |
| ✅ | [054 On your phone](specs/054-phone-app/spec.md) | **Your phone** walks you from nothing to an icon on the home screen, over your own Tailscale network. Pair a phone with a one-time code, remove it at once. **Take a photo** wherever a photo goes. Every other device gets nothing until it's paired ([ADR-0026](docs/adr/0026-a-phone-is-let-in-by-pairing.md)) |
| ✅ | [055 One path for every save](specs/055-one-save-gate/spec.md) | The dashboard, your assistant and the command line can save at the same moment and every change is kept. A program that dies halfway through a save harms nothing ([ADR-0027](docs/adr/0027-one-save-gate.md)) |
| ✅ | [056 Safe photos and settings](specs/056-safe-photo-and-settings/spec.md) | A write that's cut off or overlaps another loses no photo and no setting. Clean-up leaves photos you uploaded in the last day ([ADR-0028](docs/adr/0028-safe-photo-and-settings-files.md)) |
| ✅ | [057 Slow work, away from saving](specs/057-job-runner/spec.md) | Packing, pushing and cleaning up run one at a time in the background, with a time limit. The push runs by itself every night if you want, and Settings shows how each job went ([ADR-0029](docs/adr/0029-slow-work-is-a-job.md)) |
| ✅ | [058 Nightly backup](specs/058-nightly-backup/spec.md) | Choose a folder, and every night an encrypted copy of your history and photos goes there. Once a week it restores the newest one to check it. One recovery key opens it on any computer ([ADR-0030](docs/adr/0030-the-nightly-backup-is-sealed-files-in-a-folder.md)) |
| ✅ | [059 A key per device](specs/059-a-key-per-device/spec.md) | A change from a phone is signed with the name you gave that phone, whatever it claims. Backup, clean-up and settings answer only on the computer ([ADR-0031](docs/adr/0031-the-key-signs-the-change.md)) |
| ✅ | [060 Send it twice, save it once](specs/060-safe-retries-and-changes/spec.md) | What a phone app needs to work while the computer sleeps: a change sent again is saved once, it can ask what changed since, and two edits of the same thing never erase each other ([ADR-0032](docs/adr/0032-an-id-per-change-kept-in-git.md)) |
| ✅ | [061 The phone app](specs/061-the-phone-app/spec.md) | A React Native app for Android and iPhone, in [`mobile/`](mobile/README.md): find things and say where they are, also while the computer is off. Not tried on a real phone yet ([ADR-0033](docs/adr/0033-a-phone-app-with-its-own-copy.md)) |
| ✅ | [062 The catalog](specs/062-collections/spec.md) | **Catalog** is a cabinet with your wardrobe, your shoe rack and your desk, each filled from photos. Everything without a photo gets a drawing in its own colour, and a thing keeps several versions of its picture ([ADR-0034](docs/adr/0034-a-collection-follows-from-the-category.md)) |
| ✅ | [063 A new look](specs/063-new-look/spec.md) | Pictures wherever a thing is: on the answer, on Find, in lists, on Today and on each piece of furniture. A menu down the side with every page, cooler colours and a label-like type for places. |
| ✅ | [064 The phone app on its own](specs/064-the-phone-on-its-own/spec.md) | Start on the phone without a computer or the internet, join one later and everything goes along. Catalog, places and photos on the phone, and a file to install ([ADR-0036](docs/adr/0036-a-home-can-begin-on-the-phone.md)) |
| ✅ | [065 Several homes on a server](specs/065-hosted/spec.md) | `lastseen host serve` answers for several homes, each with its own people and folder, by invitation. The phone app pairs with it too. In [`deploy/`](deploy/README.md) is a container with a certificate of its own. Local stays the default, and nothing is online. |
| ✅ | [066 Shop-style pictures](specs/066-shop-style-pictures/spec.md) | Take photos of your clothes, shoes and desk things to Gemini or ChatGPT in small packs, and bring back clean, ironed pictures. Or to Claude, which draws them in code, all in one style. lastseen finds which is which, says what the AI changed, and always keeps your original ([ADR-0035](docs/adr/0035-pictures-improved-in-your-own-ai-app.md)) |
| ✅ | [067 The real product](specs/067-the-real-product/spec.md) | Say which product a thing is: brand, model, the code on its label or barcode, and shop links, while adding it or later, on the web and the phone. Then buy it again or send it to a friend. Your own AI app can look for it on the web, and knows what it's looking at when you tick **Include product details** ([ADR-0038](docs/adr/0038-products-are-found-by-you-or-your-ai-app.md)) |
| 🗺️ | [024 Google Timeline](specs/024-google-timeline/spec.md) · [025 Google Calendar](specs/025-google-calendar/spec.md) · [026 Phone & assistants](specs/026-phone-and-assistants/spec.md) | Planned: see the [roadmap](docs/roadmap.md). Timeline exports become suggested events; your events go to a "lastseen" calendar; a local MCP server (which could serve the 046 pack live), and a phone PWA over your tailnet |
| 🗺️ | Iteration 6: [038, 042, 044+](docs/roadmap.md#iteration-6-planned) | Planned: maintenance and consumables, trips, and more. Each has a ready prompt in [PROMPTS.md](PROMPTS.md#iteration-6) |
| 📝 | 007–013 | Photo ingest, item enrolment and re-ID, detection, coverage-based negative evidence, place recognition, splats, gatehouse login. See [PROMPTS-perception.md](PROMPTS-perception.md) |

Bills, memberships and renewals are documents, so they live in the sibling project **docpilot** (specs 010 and 011, the commitments tracker).

| ![The catalog: a wardrobe, a shoe rack and a desk, with a picture for each thing](docs/screenshots/catalog.png) | ![The wardrobe: one outfit to wear, then shelves of garments drawn in their own colours](docs/screenshots/wardrobe.png) |
|---|---|
| ![Today: what's in use, with a picture for each](docs/screenshots/today.png) | ![Events: routines and the timeline](docs/screenshots/events.png) |
| ![The floor plan with the Desk open beside it: its shelves and what's on each](docs/screenshots/map-plan.png) | ![Dragging a t-shirt from the wardrobe to a shelf of the TV unit on the floor plan](docs/screenshots/map-move.png) |
| ![Lost and found: the plan coloured by where past searches ended, the sofa darkest](docs/screenshots/map-lost.png) | ![Contents report: the total you paid, then every thing by room with where it's kept](docs/screenshots/report.png) |
| ![QR labels: boxes and places ticked, and the sticker sheet they print on](docs/screenshots/labels.png) | ![In a phone's browser: the answer first, with the tab bar and the Log button](docs/screenshots/phone.png) |

![The phone app: find a thing, the catalog and the places, all kept on the phone](docs/screenshots/phone-app.png)

## Run it

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 20+, and git.

```bash
make install      # backend (uv) + web (npm)
make build        # build the dashboard into web/dist
make models       # optional: the two small models that name clothes in photos (66 MB, checked)
make seed         # optional: a sample home with four weeks of invented history (a steady week), clothes, lists and trips
make api          # http://127.0.0.1:8000 serves the API and the dashboard
```

On Windows PowerShell, use `./dev.ps1`:

```powershell
.\dev.ps1 install   # backend (uv sync) + web (npm install)
.\dev.ps1 build     # build web/dist
.\dev.ps1 seed      # seed sample inventory into data/
.\dev.ps1 compact   # delta-pack git objects & build commit-graph (the server does it by itself every 250 changes)
.\dev.ps1 api       # serve API + dashboard on http://127.0.0.1:8000
.\dev.ps1 mcp       # run local stdio MCP server for AI agents
.\dev.ps1 check     # pytest + vitest + tsc + scripts/check_scenarios.py
```

Open it and **Get started** walks you through your home (or loads the sample). For frontend work, run `make api` and `make web` together, then open http://127.0.0.1:5173.

lastseen only answers on this computer: `127.0.0.1`, `localhost` or `[::1]`. To reach it by another name (your
tailnet name, for example), set `LASTSEEN_ALLOWED_HOSTS=mac.tail1234.ts.net` (comma-separated; `*.ts.net` allows
every name under it). Reads work from anything, like the `curl` above; a script that writes must send the header
`X-Lastseen: 1`, the same one the dashboard sends, so that other web pages can't make changes (ADR-0012).

Your data lives in `data/` (gitignored):

```
data/
├── world/         # a git repo: categories, locations (+ plan geometry, people you lend to), items,
│                  #   outfits, lists, routines, and append-only JSONL logs: sightings/, checks/, uses/,
│                  #   laundry/, events/, searches/ (finished lost-mode searches), loans/ (lent, borrowed,
│                  #   returned); an undo appends a retraction to the same log. (scans/, in older homes, is the
├── models/        # only after `make models`: the two closet models, not in backups
│                  #   retired photo map's history: kept, no longer read)
├── blobs/         # photos by sha256, EXIF stripped
├── config/        # local settings: sample.json marks the sample home (spec 047), labels.json is the address on QR labels (037)
├── set-aside/     # only after "Start my own home": the sample's repo, kept
├── recovered/     # only after a crash mid-save: the half-written files, set aside on start (ADR-0011)
└── lastseen.db    # SQLite projection, disposable: `make rebuild` recreates it from git
```

### Back up and restore

**By itself, every night:** Settings, Nightly backup. Give it a folder (a USB drive, or one your cloud app syncs) and keep the recovery
key it shows you somewhere other than this computer. To get everything back on any computer:

```bash
uv run --project backend lastseen restore "/media/usb" --into ~/lastseen-restored     # asks for the recovery key
```

**By hand, one file, not encrypted:**

```bash
make export                                   # ~/lastseen-YYYYMMDD.tar.gz: the world repo (git bundle), photos, items.csv, MANIFEST.json
make restore ARCHIVE=~/lastseen-20261003.tar.gz INTO=~/lastseen-restored   # into a new or empty folder, then checked
LASTSEEN_DATA=~/lastseen-restored make api    # run the restored copy
```

An export checks itself before it finishes (it rebuilds its own bundle and counts), and a restore compares the commit and
every count with the manifest, and leaves the folder empty if anything differs. Settings and Google imports are never in this
archive. It describes your home: keep it private (ADR-0016).

Try it yourself:

```bash
cd data/world
git log --oneline -- items/steve-madden-watch.yaml   # every version of the watch
git log -p -- uses/                                  # a diary of what you used, including undos
git log --format='%h %s' --grep='^Undoes:'           # every undo, and (in its trailer) what it took back
git log -p -- locations.yaml | grep -A6 geometry     # how the floor plan changed
git log --format='%h %<(9)%(trailers:key=Kind,valueonly) %s' | head   # every change, with its kind
git log --format='%h %(trailers:key=When,valueonly) %(trailers:key=Routine,valueonly) %s' --grep='^Routine: gym' -i  # every gym run, when it happened (049)
git show $(git log -1 --format=%h --grep='^event:')   # the last trip: every object it moved, one commit
```

## Events: one trip, one commit

"Going to the office by car" moves a wallet, keys and a charger at once. Record it as an event (Today: type `off to the office by car with wallet and house keys`, or tap a routine; or Events › New event, optionally from a photo whose capture time becomes the event time). lastseen writes **one commit** that appends the event, appends one sighting per object and rewrites each object's `items/<id>.yaml` (so each object gets its own new blob):

```
event: Office by car (5 items)

- MacBook charger: Bag → Office
- Wallet: Hall / Entry table / Key bowl → Bag
…

Kind: event
Event: e_20260929T082500_3fa2c1
Items: airpods-pro, car-key-fob, house-keys, macbook-charger, wallet
```

Type `back home` (or press **Bring back**) and everything still where the trip left it goes back to where it was, as a second event. Things you moved since are left alone.

## Your assistant knows where things are

After about a week of logging (Get started's routines and the quick log make that a few taps a day), open **Assistant**:

1. **Download LASTSEEN.md** (about 3,000–5,000 tokens for a home of 30–60 things). It has instructions for the assistant,
   every thing with where it is now and how sure lastseen is, your places, your week ("Mon: Office by car ~08:20 · Gym
   ~18:15"), each activity and what it takes, and an empty Journal. People's names can be initials or left out.
2. Put it in a **Claude project** on your phone (or attach it in Gemini or ChatGPT), with the project instructions from the page.
3. Ask: "Where's my water bottle?" It checks the journal, then "now", then your habits, and gives up to three places with reasons.
   Tell it: "I put the water bottle in the car". It answers with a journal line: `- 2026-10-04 08:10 · put water bottle in the car`.
4. Back at the computer, paste its journal (or the whole updated file) into **Bring your assistant's journal back**: each
   line is previewed, then imported as its own commit at its own time, marked `Via: journal …` in History, with Undo. The
   same lines twice change nothing.

```bash
uv run --project backend lastseen context --out ~/LASTSEEN.md      # the same file from the command line (--json for agents)
uv run --project backend lastseen journal ~/Downloads/LASTSEEN.md  # preview its journal; add --apply to import
uv run --project backend lastseen log --out ~/lastseen-log.jsonl   # the whole history as JSON lines, for your own pattern mining (049)
```

## How it works

```mermaid
flowchart TB
  browser["Dashboard in the browser<br/>(React)"]
  phone["Phone browser<br/>(optional, over Tailscale)"]
  ai["AI assistant on this computer<br/>(Claude, Gemini CLI)"]

  subgraph computer["Your computer"]
    guard["Guard<br/>only known host names,<br/>writes need a header"]
    api["API server<br/>(FastAPI)"]
    mcp["MCP server<br/>(own process)"]
    cli["Command line<br/>(own process)"]
    world["World service<br/>every rule, every read and write"]
    closet["Closet models<br/>name clothes in photos<br/>(optional)"]

    git[("World repo<br/>git, the source of truth")]
    db[("SQLite<br/>fast copy, disposable")]
    blobs[("Photos<br/>files named by their hash")]
    config[("Settings<br/>JSON files")]
  end

  hook["Webhook for reminders<br/>(optional)"]
  remote["Private git remote<br/>(optional backup)"]

  browser --> guard
  phone -.-> guard
  guard --> api --> world
  ai --> mcp --> world
  cli --> world
  world -.-> closet
  world -- "first: commit" --> git
  world -- "then: copy" --> db
  world --> blobs
  world --> config
  world -.-> hook
  git -.-> remote

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef outside fill:#e5e7eb,stroke:#6b7280,color:#0f172a
  class guard,api,mcp,cli,world,closet app
  class git,db,blobs,config data
  class browser,phone,ai,hook,remote outside
```

More pictures, and the improved design that comes before a phone app: [diagrams/](diagrams/README.md).

Writes go to git first, then the projection. If git fails, nothing changes (SC-003-09). Nothing is ever deleted
from the logs: an undo is a new commit that appends a retraction, and every read skips retracted records (ADR-0013). See [docs/architecture.md](docs/architecture.md) and the ADRs in [docs/adr](docs/adr).

## Develop

```bash
make check                    # pytest + vitest + tsc + scenario coverage
make test                     # backend pytest (about 580 tests: seeded tests make real commits) and vitest (183)
scripts/check-scenarios.sh    # every SC-id in a finished spec has a test, unless it's tagged (manual)
```

Tests use real git and real SQLite in temporary folders, never your `data/`. Scenarios that only a person can check
in the browser are tagged *(manual)* in their spec until the Playwright pass (PROMPTS.md §4).

The workflow is spec-first: write or extend `specs/NNN-*/spec.md` with `SC-NNN-NN` scenarios, then red tests, then code. [PROMPTS.md](PROMPTS.md) has ready-made prompts for Claude Code.

## Privacy

- lastseen listens on this computer only. Another device gets in through your own Tailscale network, and only once you've
  paired it with a code (open Your phone). The phone keeps the app's empty shell, never your things.
- `data/` never leaves your machine, and the `.gitignore` keeps it out of this repo.
- **LASTSEEN.md does leave it, on purpose**: you give it to an AI chat. It holds names of things and places, times, and
  habits, never photos, prices, coordinates or the plan's geometry; people can be initials or left out, notes left out.
  Treat it like a diary page: share it with an assistant you trust, not in public.
- People you lend to or borrow from are just the names you type ("Sam", "Mum"), and where each thing lives is a place id. Both are stored in the private world repo (`locations.yaml`, `items/`, `loans/`) like everything else; lastseen refuses a name that holds an email address, a phone number or a link.
- Photos are re-encoded without EXIF (GPS, camera serial).
- The sample home, wardrobe and prices are invented.
