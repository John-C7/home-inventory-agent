# Modules: built today

Three layers: ways in, the World service, and storage. `World` is one class made of 15 mixins, so all of it shares one `self`.

```mermaid
flowchart TB
  subgraph in["Ways in"]
    direction LR
    guard["guard.py<br/>who may call"]
    api["api.py<br/>122 routes"]
    mcp["mcp_server.py<br/>agent_tools.py"]
    cli["cli.py"]
  end

  subgraph svc["World (service.py + 15 mixins)"]
    direction LR
    write["Changes<br/>sightings, events, loans,<br/>lists, lost mode, plan,<br/>bulk add, undo"]
    read["Views<br/>find, today, place, wardrobe,<br/>history, report, reminders,<br/>assistant pack"]
    closet["digitise.py<br/>PR 9, not merged"]
  end

  subgraph pure["Pure logic, no files"]
    direction LR
    search["search.py"]
    locator["locator.py"]
    patterns["patterns.py"]
    cl["closet.py<br/>PR 9, not merged"]
  end

  subgraph side["Around it"]
    direction LR
    rem["reminders.py<br/>background timer"]
    sync["sync.py<br/>git remote,<br/>encrypted bundle"]
    backup["backup.py<br/>export, restore"]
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
  side --> svc
  side --> store

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef unmerged fill:#f3f4f6,stroke:#6b7280,color:#0f172a,stroke-dasharray:5 4
  class guard,api,mcp,cli,write,read,search,locator,patterns,rem,sync,backup app
  class repo,st,cache,photos data
  class closet,cl unmerged
```

- **What's good:** the thinking parts (search, "where is it probably", habits) touch no files, so they're easy to test and to reuse.
- **What's heavy:** `World` holds every feature. Any mixin can call any other, so a change in one place can surprise another.

Module by module, with the reasons: [docs/architecture.md](../../docs/architecture.md).
