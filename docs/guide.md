# Using lastseen

The details behind the [README](../README.md): how to reach it, where your data is, backups, events, and your assistant.

## Windows

Use `dev.ps1` in PowerShell:

```powershell
.\dev.ps1 install   # backend (uv sync) + web (npm install)
.\dev.ps1 build     # build web/dist
.\dev.ps1 seed      # seed sample inventory into data/
.\dev.ps1 compact   # delta-pack git objects & build commit-graph (the server does it by itself every 250 changes)
.\dev.ps1 api       # serve API + dashboard on http://127.0.0.1:8000
.\dev.ps1 mcp       # run local stdio MCP server for AI agents
.\dev.ps1 check     # pytest + vitest + tsc + scripts/check_scenarios.py
```

## Two optional extras

- `make models` fetches two small models (66 MB, checked) that name the clothes in your photos, on your own computer.
- For work on the web app, run `make api` and `make web` together, then open http://127.0.0.1:5173.

## Where it answers

Ask it from a script, too:

```
$ curl -s 'localhost:8000/api/search?q=Steve%20madden%20watch' | jq -r '.results[0].answer'
Location: Top shelf of the desk, Room 1 · Last seen: Tue 29 Sep 2026, 21:40 · Version 0e0abd6
```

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
│                  #   retired photo map's history: kept, no longer read)
├── models/        # only after `make models`: the two closet models, not in backups
├── blobs/         # photos by sha256, EXIF stripped
├── config/        # local settings: sample.json marks the sample home (spec 047), labels.json is the address on QR labels (037)
├── set-aside/     # only after "Start my own home": the sample's repo, kept
├── recovered/     # only after a crash mid-save: the half-written files, set aside on start (ADR-0011)
└── lastseen.db    # SQLite projection, disposable: `make rebuild` recreates it from git
```

## Back up and restore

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

## Read your history with git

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

## Privacy in detail

- lastseen listens on this computer only. Another device gets in through your own Tailscale network, and only once you've
  paired it with a code (open Your phone). A phone's browser keeps only the app's empty shell. The phone app keeps its own copy of your things, without prices, receipts or history.
- `data/` stays on your machine unless you set up a backup folder, a git remote or the phone app, and the `.gitignore` keeps it out of this repo.
- **LASTSEEN.md does leave it, on purpose**: you give it to an AI chat. It holds names of things and places, times, and
  habits, never photos, prices, coordinates or the plan's geometry; people can be initials or left out, notes left out.
  Treat it like a diary page: share it with an assistant you trust, not in public.
- People you lend to or borrow from are just the names you type ("Sam", "Mum"), and where each thing lives is a place id. Both are stored in the private world repo (`locations.yaml`, `items/`, `loans/`) like everything else; lastseen refuses a name that holds an email address, a phone number or a link.
- Photos are re-encoded without EXIF (GPS, camera serial).
- The sample home, wardrobe and prices are invented.
