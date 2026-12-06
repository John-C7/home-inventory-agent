# 003: Plan

## Components
- `worldrepo.py`: `transaction()` (remember originals → write → `git add` → `git commit -- paths` → rollback on failure), `log_file`, `cat_many` (`git cat-file --batch`), `diff`, `history`, `latest_commit_per_file`, `record_commits`.
- `store.py`: SQLite projection with `replace_all` (rebuild) and incremental `put_*` / `add_*`. `snapshot()` for equivalence tests.
- `service.py`: `record_sighting`, `record_bulk`, `record_check`, `versions`, `previous`, `diff`, `history`, `rebuild`.
- `photos.py`: EXIF-free re-encode, sha256 addressing, 20 MB cap.

## Risks
- Git subprocess cost: 4–5 calls per write (~100 ms). Acceptable. If it hurts, batch through `git fast-import` or use pygit2.
- Clock skew between `seen_at` and `recorded_at` is allowed up to +5 min.
