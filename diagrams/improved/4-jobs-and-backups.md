# Jobs and backups: improved

> **Proposed. Not built.** Today's version: [running it](../as-built/5-running-it.md).
> It changes one rule, so it needs an ADR: [ADR-0016](../../docs/adr/0016-a-portable-export-and-a-restore-drill.md) keeps settings out of every archive.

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
    clean["Clean up photos,<br/>squash history"]
    push["Push to the git remote,<br/>if you use one"]
    remind["Send reminders"]
  end

  asks --> list --> worker --> work

  classDef new fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
  class clock,saves,button,list,worker,backup,pack,clean,push,remind new
```

- **One job at a time** means a clean-up or a squash can never pull files away from a running backup.
- **Packing** still holds the shared lock, so it runs at a quiet moment. A save that lands on it waits a little.
- **The push** goes to a new branch after a squash, because the old one would refuse it.

## The nightly backup

```mermaid
flowchart LR
  fix["Pick today's commit<br/>(saves can go on)"] --> hist["History<br/>as a git bundle"]
  fix --> photos["Photos the history<br/>refers to, new ones only"]
  fix --> set["Reminder choices<br/>and label address"]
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

- **Settings that stay out:** device keys, the webhook address and the git remote address, because they can hold secrets.
- **Your recovery key** is shown once, and you keep it somewhere other than this computer. Without it a backup can't be opened after a dead disk. The weekly restore asks nothing of you, but Settings reminds you to test your own copy of the key.
- **A missed night** (the computer was off) runs at the next start.

The checking half exists already: `lastseen export` rebuilds its own copy and counts. This runs it without you.

## Photos and settings, made safe

| Today | Improved |
|---|---|
| A photo is written straight to its final name. If that's cut off, uploading it again doesn't repair it | Write to a temporary name, then rename. Replace a file that doesn't match its hash |
| Clean-up removes any photo nothing refers to, even one you uploaded a moment ago | Leave photos younger than a day. Uploading a photo again counts as new |
| Two changes to a settings file at once: the last one wins | Read, change and write under one lock |
