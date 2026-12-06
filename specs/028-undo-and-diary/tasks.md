# 028 tasks

- [x] T1 [AI] Spec, plan, tasks; ADR-0013 append-only retraction
- [x] T2 [AI] Failing tests first: undo of a sighting, a check, a routine run, a pack and a wash; refusals; rebuild equivalence; sentences; field changes; undo flags on rows; run counts (SC-028-01 to -11)
- [x] T3 [AI] Store: retractions table, `commits.undoes`, retracted ids skipped in every read, `undo_state`, snapshot; `SCHEMA_VERSION` 4
- [x] T4 [AI] `undo.py`: `undo_commit` under the world lock; `Undoes:` trailer and `undo <verb>` kinds; `POST /api/commits/{sha}/undo`
- [x] T5 [AI] History: `describe()` sentences, `field_changes`, `undoable`/`undone_by`, time travel without retracted sightings; summary `recent` rows
- [x] T6 [AI] Web: Undo on every everyday write, in-flight guards, the ✓ ×N badge on Today, toast copy from the response
- [x] T7 [AI] Web: History as a diary (sentences, undone rows, kind dots, 14 days on phones, pinned `?commit=` panel, field-change table, the diff behind a disclosure); Events copy
- [ ] T8 [HAND] Playwright checks for SC-028-12 to -15
- [ ] T9 [HAND] Undo for catalogue edits on the server (an `item: edit` undone by writing the previous file back), if the client-side Undo turns out not to be enough
