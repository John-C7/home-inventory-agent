# 049: Git-first history, and a history you can mine

**Repo:** lastseen   **Status:** done (iteration 6). SC-049-07 is checked by hand   **Date:** 2026-10-03
**Depends on:** 020 (structured commits, the commit index), 021 (events: one commit each), 028 (the diary), 046 (`Via:`)

## Why
"Make the history show the git commit, like it was doing before, and what happened for the events in git. Make it more
git based and optimized, for data pattern matching for further optimization later on." Since 028 History opened as a diary
of sentences and git's view hid behind *Show git details*, which stayed off. The commits themselves said what kind of
change and which things, but not where, when it happened (a journal line or a backdated sample is committed later than it
happened) or which routine an outing was, so mining them meant parsing JSONL in every commit.

## What you get
**History opens as a git log** (**Git log** | **Diary**, remembered per browser): a commit graph down the day (a dot per
commit in its kind's colour, ringed for an outing), the short hash, git's subject, chips from its trailers (*routine Gym*,
*↩ way back*, *from your assistant*, *undoes 1a2b3c4*, *happened 08:10* when that isn't the commit time), how many files,
and the diary sentence under it. Opened, a commit is `git show`: hash, parent (a link), commit date and when it happened,
the message, its trailers as a list, `git -C data/world show <hash>` with Copy, then every file with its blobs before → after
and its diff, and **See its way back** / **See the outing it returns from**. Filters gain **Any weekday** (when it
happened) and **From your assistant**. *Show git details* is on by default again everywhere else (item versions, answers).

**Events** show each outing's commit and **What happened in git**: the same `git show` in place: the line in
`events/…jsonl`, one sighting per thing in `sightings/…jsonl`, and a new blob per object in `items/`.

**Commits say more** (new commits only; nothing is rewritten): after `Kind`, `Event`, `Undoes`, `Via` and `Items`, the
trailers `Places:` (every place the records name), `When:` (the earliest record time: when it happened), `Routine:` (an
event's routine) and `Returns:` (the outing a way back returns from). `git log --format='%h %(trailers:key=When,valueonly)
%(trailers:key=Routine,valueonly) %s'` reads them with git alone.

**The commit index knows the same facts for every commit**, old ones included (read from the records each commit
appended): `happened_at`, `weekday`, `hour`, `routine`, `returns` and `moves` (item → place), indexed by weekday and hour
and by routine (schema 9). `GET /api/commits` filters by `weekday`, `routine` and `via=journal`.

**The history as data**: `GET /api/commits/log.jsonl` (History › *Download the log as JSON lines*) and
`lastseen log [--out FILE|-]`: one JSON object per commit, oldest first: `sha`, `parent`, `committed_at`, `happened_at`,
`weekday`, `hour`, `kind`, `verb`, `subject`, `event`, `routine`, `returns`, `via`, `undoes`, `undone_by`, `items`,
`places`, `files` and `moves` with **where each thing was before** (replayed; an undone commit doesn't move anything).

## Scenarios

### SC-049-01 New commits say where, when and which routine in their trailers
Then  a routine's run carries `Routine`, `Places` and `When` (the event's time), its way back `Returns`, and `git log` reads `When` itself
And   a journal line committed later carries `When` at the line's own time

### SC-049-02 The commit index knows when things happened, for old and new commits
Then  every routine run in the sample (committed before these trailers existed) has its routine, `happened_at` (the event's time), weekday, hour and moves; every way back names the outing; rebuild equals the projection; an undo's records say nothing of their own

### SC-049-03 History filters by weekday, routine and the assistant
Then  `routine=gym`, `weekday=<that day>` and `via=journal` return only matching commits; a bad weekday or via is 422, an unknown routine 404

### SC-049-04 A commit shows its git message and links an outing and its way back
Then  the detail has the message, its trailers in order, `git -C data/world show <short>`, the way back's commit (and from the way back, the outing's), and an outing's files are its events line, its sightings and one item file per thing

### SC-049-05 The mining log has every commit, with moves replayed
Then  one row per commit in git order, each naming its parent; moves say where each thing was before, an undone move doesn't count, and the undo is flagged both ways
And   `GET /api/commits/log.jsonl` downloads it (one line per commit) and `lastseen log --out` writes the same

### SC-049-06 The git log's helpers
Then  History opens as git unless you chose the diary; trailers become chips (routine, way back, assistant, undo, a different time); the query carries only the filters in use; git details default to on (vitest)

### SC-049-07 History and Events in the browser (manual)
At 1280 and 390 px: Git log with its graph and chips, a commit opened as `git show` with blobs and diffs, Diary still works; an event's **What happened in git**
