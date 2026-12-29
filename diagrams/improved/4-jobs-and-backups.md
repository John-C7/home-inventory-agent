# Jobs and backups: improved

> **The job runner is built** (2026-12-29, [spec 057](../../specs/057-job-runner/spec.md)), apart from the nightly backup, which is still proposed.
> How it works in the code: [running it](../as-built/5-running-it.md#slow-work).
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
- **Packing** holds no lock. git can pack while others write, so a save never waits for it.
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

Built (spec 056): see [how it works today](../as-built/3-saving-and-reading.md#photos-and-settings).
