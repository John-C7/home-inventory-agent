# Modules: built today

Three layers: ways in, the World service, and storage. `World` is one class made of 19 mixins, so all of it shares one `self`.

```mermaid
flowchart TB
  subgraph in["Ways in"]
    direction LR
    guard["guard.py<br/>who may call"]
    api["api.py<br/>139 routes"]
    mcp["mcp_server.py<br/>agent_tools.py"]
    cli["cli.py"]
  end

  subgraph svc["World (service.py + 19 mixins)"]
    direction LR
    write["Changes<br/>sightings, events, loans,<br/>lists, lost mode, plan,<br/>bulk add, undo"]
    read["Views<br/>find, today, place, wardrobe,<br/>history, report, reminders,<br/>assistant pack"]
    closet["digitise.py<br/>photos to garments"]
    gate["savegate.py<br/>the one way to save"]
    keep["storage.py<br/>packing, clean-up"]
    since["changes.py<br/>what changed since,<br/>for a phone"]
  end

  subgraph pure["Pure logic, no files"]
    direction LR
    search["search.py"]
    locator["locator.py"]
    patterns["patterns.py"]
    cl["closet.py<br/>cut-outs, colours"]
  end

  subgraph side["Around it"]
    direction LR
    vision["vision.py<br/>closet models,<br/>optional"]
    jobs["jobs.py<br/>slow work, one at a time"]
    rem["reminders.py"]
    sync["sync.py<br/>git remote,<br/>encrypted bundle"]
    backup["backup.py, nightly.py<br/>export, restore,<br/>nightly backup"]
    crypt["crypt.py<br/>encryption"]
  end

  subgraph store["Storage"]
    direction LR
    repo["worldrepo.py<br/>transactions, locks, history"]
    st["store.py<br/>SQLite, commit index"]
    cache["cache.py<br/>in memory, per commit"]
    photos["photos.py<br/>no EXIF, by hash"]
  end

  in --> svc
  svc --> pure
  svc --> store
  svc --> vision
  jobs --> rem & sync & backup
  backup & sync --> crypt
  side --> svc
  side --> store

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  class guard,api,mcp,cli,write,read,closet,gate,keep,since,cl,vision,jobs,crypt,search,locator,patterns,rem,sync,backup app
  class repo,st,cache,photos data
```

- **What's good:** the thinking parts (search, "where is it probably", habits) touch no files, so they're easy to test and to reuse.
- **What's heavy:** `World` holds every feature. Any mixin can call any other, so a change in one place can surprise another.

Module by module, with the reasons: [docs/architecture.md](../../docs/architecture.md).
