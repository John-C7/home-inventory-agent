# Saving and reading: built today

## Saving: "keys are in the bowl"

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant API as Guard + API
  participant W as World
  participant G as World repo (git)
  participant S as SQLite

  You->>API: POST /api/sightings
  API->>W: record_sighting
  W->>S: read the item and the place, check the request
  Note over W: take this process's lock
  W->>S: catch up if git has moved on (most saves, not all)
  Note over W,G: take the lock shared by all processes
  W->>G: append the log line, rewrite the item's file
  W->>G: git add, git commit
  G-->>W: commit id
  W->>S: add the commit to the index
  Note over W,G: release the shared lock
  W->>S: save the record, the item and the new commit id
  W-->>API: done
  API-->>You: 201, with the commit id for Undo
```

- If the commit fails, the files are put back and SQLite is never touched.
- If the program dies before the commit, the half-written files are set aside at the next start. If it dies after it, SQLite catches up from git.
- One save runs git 5 times and took 0.12 to 0.16 s in a test. That's fine for a home.
- **The gap:** the checks and the reads (steps 3 and 4) happen before the lock that all processes share. That's [weak point 1](../design-note.md#weak-points-in-todays-code).

## Reading: "where are my keys?"

```mermaid
flowchart LR
  q["GET /api/search"] --> same{"Has git moved on<br/>since last time?"}
  same -- "no" --> cached{"In the cache<br/>for this commit?"}
  same -- "yes" --> catchup["Catch SQLite up<br/>from the new commits"] --> cached
  cached -- "yes" --> answer["Answer"]
  cached -- "no" --> sql["Read SQLite"] --> think["Search + locator"] --> answer

  hist["GET an old version<br/>or a diff"] --> git[("World repo")] --> answer

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  class q,same,cached,catchup,answer,think,hist app
  class sql,git data
```

## Starting up

```mermaid
flowchart LR
  start["Start"] --> dirty{"Half-written files<br/>in the world repo?"}
  dirty -- "yes" --> aside["Copy them to data/recovered<br/>and go back to the last commit"] --> match
  dirty -- "no" --> match{"SQLite at the same commit<br/>and table version?"}
  match -- "yes" --> serve["Serve"]
  match -- "no" --> rebuild["Rebuild SQLite from git"] --> serve

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  class start,dirty,aside,match,serve,rebuild app
```
