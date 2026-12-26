# Running it: built today

```mermaid
flowchart LR
  subgraph tail["Your private network (optional)"]
    phone["Phone browser"]
  end

  subgraph computer["Your computer"]
    serve["tailscale serve<br/>HTTPS"]
    api["lastseen API + dashboard<br/>listens on this computer only"]
    timer["Reminder timer<br/>inside the API"]
    browser["Browser"]
    data[("data/ folder<br/>world, photos, settings, SQLite")]
    models["data/models<br/>PR 9, not merged"]
  end

  subgraph manual["Backups you start yourself"]
    export["lastseen export<br/>history + photos, checked"]
    bundle["Encrypted bundle<br/>history only"]
    push["Push to a git remote<br/>history only"]
  end

  hook["Webhook"]

  phone -.-> serve -.-> api
  browser --> api --> data
  api -.-> models
  timer -.-> hook
  timer --> data
  data --> export
  data --> bundle
  data --> push

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef data fill:#fef3c7,stroke:#b45309,color:#0f172a
  classDef outside fill:#e5e7eb,stroke:#6b7280,color:#0f172a
  classDef unmerged fill:#f3f4f6,stroke:#6b7280,color:#0f172a,stroke-dasharray:5 4
  class api,timer,serve,export,bundle,push app
  class data data
  class phone,browser,hook outside
  class models unmerged
```

| Who's calling | What the guard asks for | What they can do |
|---|---|---|
| This computer | A known host name, and a header on every write | Everything |
| A host name you allowed, no API token set | The same | Everything, storage and backup settings included |
| A host name you allowed, API token set | One shared token | Everything. But the dashboard doesn't send a token, so it stops working on the phone |

- If you turn it on, the push also runs when you press Compact or run `lastseen compact`. The packing that happens by itself every 250 saves doesn't push.
- Photos are only in `lastseen export`. No automatic backup includes them.
