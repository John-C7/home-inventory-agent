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
  safe["Your backup folder<br/>encrypted, nightly"]
  push["Private git remote<br/>history only,<br/>nightly if you like"]

  hook["Webhook"]

  phone -.-> serve -.-> api
  browser --> api --> data
  api -.-> models
  worker -.-> hook
  worker -.-> push
  worker -.-> safe
  worker --> data
  data --> export
  data --> bundle

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef outside fill:#e5e7eb,stroke:#6b7280,color:#0f172a
  class models,api,worker,serve,export,bundle app
  class data data
  class phone,browser,hook,push,safe outside
```

| Who's calling | What the guard asks for | What they can do |
|---|---|---|
| This computer | A known host name, and a header on every write | Everything |
| A paired phone | Its own key: a browser's in a cookie, an app's in a header | Look, log, edit, undo, signed with its name. Not phones, reminders, backup, clean-up or rebuild |
| A script on another device | The API token, if you set one | The same as a phone, signed "API token" |
| Any other device | – | Only the empty app page, and pairing with a code |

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
    backup["Back up,<br/>test the backup"]
  end
  note["How it went,<br/>shown in Settings"]

  asks --> list --> worker --> lock
  cli --> lock
  lock -- "no" --> work --> note
  lock -- "yes" --> wait["Wait your turn"]
  note -- "the clock's failed" --> later["Again after 5, 30<br/>and 120 minutes"] --> list

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  class clock,button,worker,cli,lock,pack,push,clean,archive,remind,backup,note,wait,later app
  class list data
```

- **Saving goes on during all of them,** except while the history is squashed.
- **The push** runs every night if you tick the box, and after you press Compact. After a squash it goes to a new branch.
- A night the computer was off is made up for at the next start.

## The nightly backup

```mermaid
flowchart LR
  subgraph make["Every night"]
    snap["Bundle the history,<br/>rebuild it, count"] --> new{"Photo there<br/>already?"}
    new -- "no" --> photo["Seal it, write it"]
    photo --> hist["Seal the history"]
    new -- "yes" --> hist
    hist --> man["Manifest, last:<br/>now it counts"] --> old["Remove what's older than<br/>7 days, 5 weeks, 12 months"]
  end
  place[("lastseen-‹key id›/<br/>photos/ · backups/")]
  subgraph check["Once a week"]
    open["Open the newest one<br/>with the key"] --> back["Restore it in a<br/>temporary folder"] --> same{"Same commit, counts<br/>and photos?"}
    same -- "yes" --> good["Settings: tested, and when"]
    same -- "no" --> bad["A warning on every page.<br/>Tonight repairs it"]
  end
  man --> place --> open

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  class snap,new,photo,hist,man,old,open,back,same,good,bad app
  class place data
```

- **In it:** the whole history, every photo in use, reminder choices, the label address. **Not in it:** the webhook, the git remote, phones.
- **The recovery key** is shown once. This computer keeps a copy so it can back up alone. On another computer you type it.
- `lastseen export` still makes one unencrypted file by hand.
