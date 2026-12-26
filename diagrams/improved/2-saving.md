# Saving: improved

> **Proposed. Not built.** Today's version: [saving and reading](../as-built/3-saving-and-reading.md).

One gate that every save goes through, whichever program asks: dashboard, phone, assistant or command line. It takes the shared lock **first**, so what it checks is still true when it commits.

```mermaid
sequenceDiagram
  autonumber
  participant C as Whoever saves
  participant V as Save gate
  participant G as World repo (git)
  participant S as SQLite

  C->>V: the change + its own id (op id)
  rect rgb(220, 252, 231)
    Note over V,S: the shared lock is held from here…
    V->>S: catch up with git
    V->>S: was this op id saved already?
    alt already saved
      S-->>V: yes, in commit abc123
      Note over V,G: change nothing, answer with that commit
    else new
      V->>S: read what's there now, check the change
      V->>G: write files, commit (trailer Op: id)
      V->>S: records, commit index and head, in one step
    end
    Note over V,S: …to here
  end
  V-->>C: the commit id
```

| Today | With the gate |
|---|---|
| Each feature remembers to lock and catch up. Some forget the second part | It's in one place, so a new feature can't forget |
| Two programs saving together can drop a change | The second waits, then sees the first one's change |
| Sending the same request twice logs it twice | The second one gets the first one's answer |
| SQLite is written in two steps after a commit | One step |

**Rule for the gate:** nothing slow inside it. No network, no encryption, no photo work, no packing.
