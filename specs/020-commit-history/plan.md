# 020 plan: commit history

| Piece | Where |
|---|---|
| Message format, kind from the verb, trailers, `describe()`, `tree_files`, `parent`, the `on_commit` hook | `backend/lastseen/worldrepo.py` |
| `commits` table, filters, counts, schema version | `backend/lastseen/store.py` |
| Timeline, per-object changes, time travel, activity | `backend/lastseen/history.py` (`HistoryMixin`) |
| Body lines for multi-object moves | `service.py` `_write_sightings` |
| UI | `pages/History.tsx`, item versions in `pages/ItemPage.tsx` |

## Decisions
- **Trailers rather than JSON in the message.** They're plain text people can read in `git log`, and git itself parses them (`%(trailers)`, `--grep`).
- **The index is a projection.** Indexing never fails a write (the hook swallows errors); `rebuild()` fixes any gap.
- **Paging by `ord`, not by date.** Many commits share a second.
