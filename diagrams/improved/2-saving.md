# Saving: improved

> **Built** on 2026-12-27 ([spec 055](../../specs/055-one-save-gate/spec.md)). The op id followed on 2026-12-29 ([spec 060](../../specs/060-safe-retries-and-changes/spec.md)). How it works in the code: [saving and reading](../as-built/3-saving-and-reading.md).

One gate that every save goes through, whichever program asks: dashboard, phone, assistant or command line. It takes both locks **before it reads anything**, so what it checks is still true when it commits. The order is always the program's own lock, then the shared one. Mixing the order could freeze both.

```mermaid
sequenceDiagram
  autonumber
  participant C as Whoever saves
  participant V as Save gate
  participant G as World repo (git)
  participant S as SQLite

  C->>V: the change + its own id (op id)
  rect rgb(220, 252, 231)
    Note over V,S: both locks are held from here…
    V->>S: catch up with git
    V->>S: was this op id saved already?
    alt already saved
      S-->>V: yes, in commit abc123
      Note over V,G: change nothing, answer with that commit
    else new
      V->>S: read what's there now, check the change
      V->>G: write files and the op id, commit
      V->>S: records, commit index and head, in one step
    end
    Note over V,S: …to here
  end
  V-->>C: the commit id
```

| Before | With the gate |
|---|---|
| Each feature remembers to lock and catch up. Some forget the second part | It's in one place, so a new feature can't forget |
| Two programs saving can drop each other's changes | The second waits, then sees the first one's change |
| Sending the same request twice logs it twice | The second one gets the first one's answer |
| SQLite is written in two steps after a commit | One step |

**Rule for the gate:** nothing slow inside it. No network, no encryption, no photo work, no packing. Waiting for the shared lock gets a time limit too, so one stuck program can't stop the others for good.
