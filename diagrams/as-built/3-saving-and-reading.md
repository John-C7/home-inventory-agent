# Saving and reading: built today

## Saving: "keys are in the bowl"

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant API as Guard + API
  participant W as World, in the save gate
  participant G as World repo (git)
  participant S as SQLite

  You->>API: POST /api/sightings
  API->>W: record_sighting
  rect rgb(220, 252, 231)
    Note over W,S: take this program's lock, then the one all programs share
    W->>G: was another save cut off? set it aside
    W->>S: catch up if git has moved on
    W->>S: was this change saved before? then answer with its commit
    W->>S: read the item and the place, check the request
    W->>G: append the log line, rewrite the item's file
    W->>G: git add, git commit
    G-->>W: commit id
    W->>S: the record, the item, the commit index and the commit id, in one step
    Note over W,S: let go of both
  end
  W-->>API: done
  API-->>You: 201, with the commit id for Undo
```

- **Every save goes this way**, whichever program asks: dashboard, phone, assistant or command line. The second one waits, then sees the first one's change.
- **A phone gives each change an id.** It's written in the same commit, so a change that's sent twice is saved once (spec 060, ADR-0032).
- If the commit fails, the files are put back and SQLite is never touched.
- If the program dies before the commit, the half-written files are set aside before the next save by any program, or at the next start. If it dies after it, SQLite catches up from git.
- If another program holds the shared lock for 30 seconds, the save gives up and says so. Nothing is changed.
- One save runs git 5 times and took 0.12 to 0.16 s in a test. That's fine for a home.
- **Nothing slow happens in a save.** Packing, pushing and cleaning up are [jobs](5-running-it.md#slow-work).

## Photos and settings

These live outside git, so each is written beside its place and moved over it (spec 056, ADR-0028).

```mermaid
flowchart LR
  subgraph photo["A photo"]
    up["Upload"] --> shrink["Shrink it,<br/>off the main thread"] --> plock["Photo lock"] --> whole{"Same file<br/>there already?"}
    whole -- "yes" --> touch["Mark it new"]
    whole -- "no, or cut off" --> pwrite["Write beside,<br/>move into place"]
    clean["Clean-up"] --> old{"Unused and older<br/>than a day?"} -- "yes" --> plock2["Photo lock,<br/>remove"]
  end
  subgraph setting["A setting"]
    change["A change"] --> slock["Settings lock"] --> read["Read"] --> swrite["Write beside,<br/>move into place"]
    slow["Send a reminder,<br/>push a backup"] -- "when it's done" --> slock
  end

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  class up,shrink,plock,whole,touch,pwrite,clean,old,plock2,change,slock,read,swrite,slow app
```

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
