# lastseen

**Never ask "where did I last see it?" again.** lastseen remembers where your things are, where they have been, and which product each one is. It runs on your own computer and phone, and your data stays yours.

[![A 26-second tour: find a water bottle, open the desk on the floor plan, browse the wardrobe, buy a pair of sneakers again, and use the phone app offline](docs/demo/lastseen.gif)](docs/demo/lastseen.mp4)

<sub>The home in every picture is invented. Click the demo for the full-quality video.</sub>

## What it does

- **Find:** type "water bottle", typos included, and see where it is, when you last saw it and where else it may be.
- **Log in seconds:** tap, type "keys on the sofa", or record a whole trip at once. Everyday changes can be undone for a day.
- **Catalog:** turn photos into a digital wardrobe, shoe rack and desk, with outfits, wears and cost per wear.
- **Map:** draw your home, open a piece of furniture and see what is on each shelf.
- **Buy again or share:** keep the brand, product code and shop link of a thing, and send it to a friend.
- **Work offline:** the phone app keeps its own copy and syncs with your computer later.
- **Use your own AI:** let Claude, Gemini or ChatGPT answer "where is my…?", clean up your photos, or look for a product in shops.

See [every feature](specs/README.md) and the [roadmap](docs/roadmap.md).

## On the web

| Find | Catalog |
|---|---|
| ![An answer: the water bottle is in your bag, with other likely places](docs/screenshots/find-sample-home.png) | ![The catalog: a wardrobe, a shoe rack and a desk](docs/screenshots/catalog.png) |
| **Map** | **The real product** |
| ![The floor plan, with the desk open beside it](docs/screenshots/map-plan.png) | ![A pair of sneakers with Buy again, Share and its shop link](docs/screenshots/product.png) |

## On your phone

![The phone app: find a thing, the catalog and the places](docs/screenshots/phone-app.png)

Android and iPhone, built with React Native. It has been tested in an Android emulator, not yet on a real phone. [Install it](mobile/README.md).

## Quick start

You need Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 20+ and git.

```bash
make install   # backend and web packages
make build     # the web app
make seed      # optional: a sample home to explore
make api       # open http://127.0.0.1:8000
```

On Windows, use `.\dev.ps1 install`, `build`, `seed` and `api`. The [guide](docs/guide.md) covers backups, the assistant and reaching lastseen from other devices.

## How it works

```mermaid
flowchart LR
  subgraph use["What you use"]
    web["Web app<br/>React"]
    phone["Phone app<br/>React Native, own offline copy"]
    ai["AI assistant<br/>MCP"]
  end

  subgraph computer["Your computer"]
    api["API<br/>FastAPI"]
    world["World<br/>every rule, one save at a time"]
    git[("Git<br/>the source of truth")]
    db[("SQLite<br/>fast copy, can be rebuilt")]
    photos[("Photos")]
  end

  backup["Encrypted nightly backup<br/>a folder you choose"]

  web --> api
  phone <-->|"syncs over Tailscale"| api
  api --> world
  ai --> world
  world --> git
  world --> db
  world --> photos
  git -.-> backup
  photos -.-> backup

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef outside fill:#e5e7eb,stroke:#6b7280,color:#0f172a
  class api,world app
  class git,db,photos data
  class web,phone,ai,backup outside
```

**Every change is a git commit.** That gives each thing a full history, makes undo safe and means the database can always be rebuilt.

```mermaid
sequenceDiagram
  actor You
  participant Phone as Phone app
  participant World as Your computer
  participant Git
  participant DB as SQLite

  You->>Phone: "Keys on the sofa"
  Phone->>Phone: Save it here, even offline
  Phone-->>You: Done, with Undo
  Note over Phone,World: Later, when both can connect
  Phone->>World: Send the change, with its own id
  World->>Git: Commit it, once
  World->>DB: Update the fast copy
  World-->>Phone: Saved, and what else changed
```

The same code can also [serve several homes from one server](deploy/README.md). That is optional, and nothing is online today.

## Privacy

- lastseen answers only on your computer. Another device gets in only after you pair it.
- Your home lives in `data/`, which git ignores, so it never reaches this repository.
- It calls no AI service itself. You choose what to take to your own AI app, and photos lose their location first.

[Privacy in detail](docs/guide.md#privacy-in-detail)

## Learn more

| | |
|---|---|
| [Guide](docs/guide.md) | Backups, events, the assistant, and your history in git |
| [Architecture](docs/architecture.md) and [diagrams](diagrams/README.md) | How it is built |
| [Decisions](docs/adr) | Why it is built that way |
| [Phone app](mobile/README.md) and [server](deploy/README.md) | Installing and running them |
| [AI agents](docs/mcp-clients.md) | Connecting Claude or another assistant |

## Contributing

Write the spec first, then the tests, then the code. `make check` tests the backend and the web app, and `npm --prefix mobile test` the phone app. [CLAUDE.md](CLAUDE.md) holds the conventions, and [PROMPTS.md](PROMPTS.md) has ready prompts for Claude Code.
