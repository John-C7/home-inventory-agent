# High level: improved

> **Proposed. The green parts aren't built,** apart from the save gate, the job runner and the backup. For today's system see [as-built](../as-built/1-high-level.md).

The same shape: one app, one computer, git first. It gains one door for every save, a place for slow work, known devices, and backups that run by themselves.

```mermaid
flowchart TB
  browser["Dashboard"]
  phone["Phone app (first version)<br/>keeps an outbox"]
  ai["AI assistant<br/>on this computer"]

  subgraph computer["Your computer (or a small always-on one)"]
    guard["Guard + known devices<br/>each device has its own key"]
    api["API server"]
    mcp["MCP server"]
    cli["Command line"]
    views["Views<br/>find, today, history"]
    gate["One save gate (built)<br/>lock, catch up, check, commit, copy"]
    feed["Changes since… (built)<br/>for the phone"]
    jobs["Job runner (built)<br/>backup, packing, reminders"]

    git[("World repo<br/>git, the source of truth")]
    db[("SQLite<br/>fast copy, disposable")]
    blobs[("Photos<br/>and settings")]
  end

  safe["Your backup place<br/>encrypted: history, photos, some settings"]

  browser --> guard
  phone -.-> guard
  guard --> api
  ai --> mcp
  api --> views
  api --> feed
  api --> gate
  mcp --> views
  mcp --> gate
  cli --> gate
  gate -- "first: commit" --> git
  gate -- "then: copy" --> db
  gate --> blobs
  views --> db
  feed --> db
  api --> jobs
  jobs --> safe
  git --> jobs
  blobs --> jobs

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef outside fill:#e5e7eb,stroke:#6b7280,color:#0f172a
  classDef new fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
  class api,mcp,cli,views,gate,jobs app
  class git,db,blobs data
  class browser,ai,safe outside
  class guard,feed,phone new
```

**What stays, on purpose:** git as the truth, SQLite as a copy, one program, no cloud account, no second database server. In a test with 2,000 made-up things a thing's page took about 20 ms, so speed isn't the problem to solve.

Next: [saving](2-saving.md) · [devices and sync](3-devices-and-sync.md) · [jobs and backups](4-jobs-and-backups.md) · [why, and in what order](../design-note.md)
