# Jobs and backups: improved

> **Proposed. Not built.** Today's version: [running it](../as-built/5-running-it.md).

Slow work leaves the save path. One worker inside the API does one job at a time, and its list survives a restart.

```mermaid
flowchart LR
  subgraph asks["What asks for work"]
    clock["Clock<br/>nightly, hourly"]
    saves["250 saves<br/>since the last packing"]
    button["A button<br/>in Settings"]
  end

  list[("Job list<br/>small, on disk")]
  worker["Worker<br/>time limit, retries,<br/>last result in Settings"]

  subgraph work["Jobs"]
    backup["Backup"]
    pack["Pack git"]
    remind["Send reminders"]
  end

  asks --> list --> worker --> work

  classDef new fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
  class clock,saves,button,list,worker,backup,pack,remind new
```

## The nightly backup

```mermaid
flowchart LR
  fix["Pick today's commit<br/>(no lock needed after this)"] --> hist["History<br/>as a git bundle"]
  fix --> photos["Photos the history<br/>refers to, new ones only"]
  fix --> set["Settings,<br/>without keys"]
  hist --> enc["Encrypt with a<br/>standard library"]
  photos --> enc
  set --> enc
  enc --> place["Your backup place"]
  place --> check{"Once a week:<br/>restore it and count"}
  check -- "matches" --> good["Settings: last good<br/>backup, and when"]
  check -- "doesn't" --> bad["Tell you"]

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef new fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
  class hist app
  class fix,photos,set,enc,place,check,good,bad new
```

The checking half exists already: `lastseen export` rebuilds its own copy and counts. This runs it without you.

## Photos and settings, made safe

| Today | Improved |
|---|---|
| A photo is written straight to its final name. If that's cut off, uploading it again doesn't repair it | Write to a temporary name, then rename. Replace a file that doesn't match its hash |
| Clean-up removes any photo nothing refers to, even one you uploaded a moment ago | Leave photos younger than a day |
| Two changes to a settings file at once: the last one wins | Read, change and write under one lock |
