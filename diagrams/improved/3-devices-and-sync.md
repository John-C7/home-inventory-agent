# Devices and sync: improved

> **Proposed. Not built.** It extends the pairing in [spec 026](../../specs/026-phone-and-assistants/spec.md). It has to exist before a phone app does.

## Pairing a phone

```mermaid
sequenceDiagram
  autonumber
  actor You
  participant D as Dashboard on the computer
  participant A as API
  participant P as Phone

  You->>D: Settings, Devices, Add
  D->>A: make a pairing code
  A-->>D: a QR code, good once, for a few minutes
  You->>P: scan it
  P->>A: the code + a name for this phone
  A-->>P: the phone's own key
  Note over A: keeps only a hash of the key
  P->>A: every request carries the key
  Note over A: the change is signed "By" from the key, not from what the phone claims
```

## Who may do what

```mermaid
flowchart LR
  req["A request"] --> where{"From this<br/>computer?"}
  where -- "yes" --> all["Everything"]
  where -- "no" --> key{"A key that's<br/>still allowed?"}
  key -- "no" --> refuse["401, nothing else"]
  key -- "yes" --> what{"What does<br/>it want?"}
  what -- "look, log, undo" --> ok["Allowed"]
  what -- "settings, backup,<br/>clean-up, rebuild" --> only["Refused: only on<br/>the computer"]

  classDef app fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef new fill:#dcfce7,stroke:#15803d,color:#0f172a,stroke-width:2px
  class req,where,all app
  class key,refuse,what,ok,only new
```

A request through Tailscale is handed on by this computer, so it can look local. The check has to go by the host name and the
proxy's own headers, and refuse a passed-on request that calls itself `localhost`.

## Using the phone while the computer sleeps

```mermaid
sequenceDiagram
  autonumber
  participant P as Phone (outbox + last copy)
  participant A as API
  participant V as Save gate

  Note over P: offline: "keys in the bowl", 18:02
  P->>P: put it in the outbox with an op id
  Note over P,A: the computer is reachable again
  loop each change, oldest first
    P->>A: op id + the change + when it happened
    A->>V: save
    V-->>P: commit id
    P->>P: take it out of the outbox
  end
  P->>A: what changed since commit abc123?
  A-->>P: the changed things and places, and the new commit
  Note over P: if abc123 isn't known any more, fetch everything again
```

**When both sides changed something**
- *Where a thing was seen:* both are kept. The one that happened last is "now". That's how sightings already work.
- *A thing's details* (name, notes): only the fields you changed are sent. If the same field changed on the computer since, the phone shows both and you pick.

## What changes in the data

| Where | New | Why |
|---|---|---|
| Commit message | `Op:` trailer | The same change sent twice is saved once, even after SQLite is rebuilt |
| SQLite `commits` | `op` column | To look that up quickly |
| `data/config/` | Paired devices: name, key hash, last used | To know a phone, and to remove a lost one. Never in git or in a backup |

Squashing the history also drops the old op ids. So squash only once every paired phone's outbox is empty.
