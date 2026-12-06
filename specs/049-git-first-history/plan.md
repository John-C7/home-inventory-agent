# 049 plan: git-first history and a history you can mine

| Piece | Where |
|---|---|
| `record_facts(records)`: places, when, routine, returns, moves; `Transaction._records`; trailers `Places`, `When`, `Routine`, `Returns`; `describe()` adds `happened_at`, `routine`, `returns`, `moves` | `backend/lastseen/worldrepo.py` |
| `commits` gains `happened_at`, `weekday`, `hour`, `routine`, `returns`, `moves` + indexes; filters; `all_commits()`; schema 9 | `backend/lastseen/store.py` |
| `commits(…, weekday, routine, via)`, `commit_log()`, `commit_detail` adds `message`, `trailers`, `git_show`, `returns_commit`, `way_back_commit`, log blobs before | `backend/lastseen/history.py` |
| `GET /api/commits/log.jsonl`; `lastseen log` | `backend/lastseen/api.py`, `cli.py` |
| Tests | `backend/tests/test_git_history.py`; `test_commit_history.py` (trailers after `Items`) |
| `CommitView`/`CommitBody` shared, with a `git` switch and `GitShowHead` | `web/src/components/CommitDetail.tsx` (moved out of History) |
| History: Git log / Diary, graph, chips, weekday and assistant filters, download | `web/src/pages/History.tsx`, `lib/gitlog.ts` (+ test) |
| Events: the commit always, **What happened in git** | `web/src/pages/Events.tsx` |
| *Show git details* on by default (`lastseen.gitDetails.v2`) | `web/src/lib/theme.ts`, `App.tsx` |

## Decisions
- **Trailers on new commits, facts from the patch for all of them.** The index never depends on a trailer being there, so
  history before 049 is as minable as history after it, and nothing is rewritten (ADR-0002).
- **`When` is the earliest record time.** That is when the outing started, the thing was seen, the journal line happened.
- **Moves keep only `to` in the index; `from` is replayed in `commit_log()`**, in commit order, skipping undone commits, so
  the index stays one row per commit with no cross-row state to keep in step.

## Deviations
- None. Next: a `patterns.py` that reads `commit_log()` instead of the logs (046 T7), and `git notes` if a commit ever needs
  facts added after the fact.
