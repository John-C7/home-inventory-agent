# High level: built today

One app on one computer. Git holds the truth, SQLite is a fast copy, and nothing needs the internet.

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
    closet["Closet models<br/>PR 9, not merged"]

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
  classDef unmerged fill:#f3f4f6,stroke:#6b7280,color:#0f172a,stroke-dasharray:5 4
  class guard,api,mcp,cli,world app
  class git,db,blobs,config data
  class browser,phone,ai,hook,remote outside
  class closet unmerged
```

- **Every change is a git commit.** SQLite can be deleted at any time and rebuilt from git.
- **Three programs can write:** the API server, the MCP server and the command line. Each runs its own copy of the World service on the same folder.
- **The phone is only a browser.** It needs the computer to be awake, and there's no offline mode.
- **The two dashed lines out** (reminders to a webhook, a git remote for backup) are off until you set them up.

Next: [inside the backend](2-modules.md) · [the improved version](../improved/1-high-level.md)
