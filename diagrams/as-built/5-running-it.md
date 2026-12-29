# Running it: built today

```mermaid
flowchart LR
  subgraph tail["Your private network (optional)"]
    phone["Phone browser"]
  end

  subgraph computer["Your computer"]
    serve["tailscale serve<br/>HTTPS"]
    api["lastseen API + dashboard<br/>listens on this computer only"]
    worker["Job worker<br/>inside the API"]
    browser["Browser"]
    data[("data/ folder<br/>world, photos, settings, SQLite")]
    models["Closet models<br/>optional download"]
  end

  subgraph manual["Backups you start yourself"]
    export["lastseen export<br/>history + photos, checked"]
    bundle["Encrypted bundle<br/>history only"]
  end
  push["Private git remote<br/>history only,<br/>nightly if you like"]

  hook["Webhook"]

  phone -.-> serve -.-> api
  browser --> api --> data
  api -.-> models
  worker -.-> hook
  worker -.-> push
  worker --> data
  data --> export
  data --> bundle

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef outside fill:#e5e7eb,stroke:#6b7280,color:#0f172a
  class models,api,worker,serve,export,bundle app
  class data data
  class phone,browser,hook,push outside
```

| Who's calling | What the guard asks for | What they can do |
|---|---|---|
| This computer | A known host name, and a header on every write | Everything |
| A host name you allowed, no API token set | The same | Everything, storage and backup settings included |
| A host name you allowed, API token set | One shared token | Everything. But the dashboard doesn't send a token, so it stops working on the phone |

## Slow work

```mermaid
flowchart LR
  subgraph asks["What asks for work"]
    clock["Clock<br/>nightly from 3:00,<br/>every 250 changes"]
    button["A button<br/>in Settings"]
  end
  list[("Job list<br/>data/config/jobs.json")]
  worker["Worker<br/>one job at a time,<br/>time limit"]
  cli["Command line"]
  lock{"Is any program<br/>doing a job?"}
  subgraph work["Jobs"]
    pack["Pack git"]
    push["Push"]
    clean["Clean up photos"]
    archive["Bundle, squash"]
    remind["Send reminders"]
  end
  note["How it went,<br/>shown in Settings"]

  asks --> list --> worker --> lock
  cli --> lock
  lock -- "no" --> work --> note
  lock -- "yes" --> wait["Wait your turn"]
  note -- "the clock's failed" --> later["Again after 5, 30<br/>and 120 minutes"] --> list

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  class clock,button,worker,cli,lock,pack,push,clean,archive,remind,note,wait,later app
  class list data
```

- **Saving goes on during all of them,** except while the history is squashed.
- **The push** runs every night if you tick the box, and after you press Compact. After a squash it goes to a new branch.
- A night the computer was off is made up for at the next start.
- Photos are only in `lastseen export`. No automatic backup includes them.
