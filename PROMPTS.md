# Prompts for Claude Code

Copy-paste prompts for continuing lastseen once you've moved it into its own repo. Each prompt assumes Claude Code reads `CLAUDE.md` first. Run one prompt per session. For specs, run the **tests** half and the **implementation** half in separate sessions, so the implementer can't bend the tests toward its code.

Perception and 3D (specs 007–013) have their own file: [PROMPTS-perception.md](PROMPTS-perception.md).

---

## 0. Port this folder into its own repo (run once)

```
This folder is lastseen, iteration 1. Make it a standalone git repo:
1. `git init -b main`. Confirm .gitignore excludes data/, node_modules, .venv, web/dist.
2. Run `make install && make check`. All tests and scripts/check-scenarios.sh must pass. Stop and report if not.
3. Add a GitHub Actions workflow (.github/workflows/ci.yml): uv + Python 3.12, Node 20;
   `make install`, `make check`, `cd web && npm run build`. No secrets needed.
4. Make the first commit: "lastseen iterations 1–2: catalogue, places, git history, search, locator v1, dashboard,
   floor plan + 3D, photo map, usage, wardrobe, checklists".
Don't push. Tell me the commands to create the GitHub repo.
```

## 1. Orient yourself (any new session)

```
Read CLAUDE.md, docs/architecture.md, docs/roadmap.md, docs/adr/*, and specs/*/spec.md headings.
Summarise in 10 lines: the write path, where each spec is implemented, and which
specs/tasks are still open (tasks.md files with [ ]). Don't change anything.
```

## 2. Automate the manual UI scenarios (spec 006)

**Session A: tests**
```
Spec: specs/006-dashboard/spec.md. Scenarios tagged "(manual)" have no automated tests.
Add Playwright (@playwright/test) to web/ with a config that starts `make api` against a temp
LASTSEEN_DATA seeded with `lastseen seed`. Write one test per (manual) scenario, each named with its
SC id. Run them and show they pass or fail. Don't change app code in this session.
Commit: test(SC-006-xx): ...
```
**Session B: fix and untag**
```
Make the Playwright tests in web/tests pass with minimal app changes. Then remove "(manual)"
from each scenario that now has a test and confirm scripts/check-scenarios.sh passes.
```

## 3. Merge duplicates (spec 001, new scenario)

```
Extend specs/001-catalogue-categories/spec.md with:
### SC-001-10 Merging duplicates keeps one history
Given items A and B are duplicates
When  I POST /api/items/A/merge {"from":"B"}
Then  B's sightings are re-attributed to A in one commit, B is archived, A's last_seen is the newer of the two
And   the commit message is "item: merge B into A"
Write the failing test first (tests/test_catalogue.py, @pytest.mark.scenario("SC-001-10")), commit it red, then implement
in service.py + api.py, and add a "Merge" button to the Organise duplicates queue.
Keep the rebuild equivalence test (SC-003-05) green: re-attribution must be representable in the world repo.
Decide how (rewrite JSONL lines vs append "reassign" records; 016's retractions are a precedent) and write docs/adr/0008 about it (0006 and 0007 are taken).
Uses (016), outfit memberships (017), routines and event moves (021) must be re-attributed too.
```

## 4. Automate the manual scenarios (014–035)

**Session A: tests**
```
Specs 014–047 have scenarios tagged "(manual)" (plan editing, Today, Wardrobe, Lists,
History, Events; since iteration 5 also the tab bar, touch targets, focus, the place sheet, the run sheet, Lost mode,
Add many; since 046/047 the Assistant page and Get started). Skip anything tagged "(retired by 048)".
Each spec's [HAND] "Playwright checks for …" task in tasks.md lists its ids.
Using the Playwright setup from prompt 2, write one test per scenario, named with its SC id.
- Get started (SC-047-07): an empty LASTSEEN_DATA opens #/start; pick 2 rooms, save, add 3 things, finish; assert
  /api/items has 3 placed things and Find no longer redirects. Then a second empty folder: Load the sample, Start my own.
- Assistant (SC-046-13): the file preview contains "## Journal"; paste two journal lines, Preview shows Ready, Import
  makes two commits whose /api/commits rows have via "journal …"; importing again shows Already in.
- History: open a commit with ?commit=<sha>, check one change card per object, then "Where was everything then?".
- Events: run a routine, check one new commit with N blobs, then "Bring back".
- 375 px: assert document.scrollingElement.scrollWidth <= 375 on every page.
Don't change app code in this session.
```
**Session B:** make them pass with minimal changes, untag.

## 4b. Do the [HAND] tasks yourself (learning, no AI code)
```
List every task tagged [HAND] in specs/*/tasks.md that isn't done. For the one I pick:
explain the idea, point me to the functions and tests involved, and suggest the failing tests I should write first.
Don't write the implementation. After I paste my version, review it against the spec and run the tests.
```
The good ones are:
- 015 T10: derive why a shift keeps planes planar.
- 015 T11: evaluate on your own photos.
- 016 T9: your own quick-log phrases.
- 017 T10: smarter outfit suggestions.
- 018 T6: "did I forget anything?".
- 022 T7: propose the room's outline from its walls.
- 020 T7: compare two commits.
- 021 T8: "forgot something?" for routines.
- 021 T9: guess an event photo's room from the room scans.
- 023 T5: hide outline parts behind nearer things.

## 4c. (retired) Metric depth model

The photo map was retired in spec 048 (ADR-0018), so this prompt is gone. Accurate 3D, if wanted, is spec 012.

## 5. Back up the world repo to a private remote

```
Add SC-003-11 to spec 003: a configured private remote (LASTSEEN_REMOTE) gets `git push` after every Nth commit
and on shutdown; /api/health reports last_push_at and behind_by. Push failures never fail a write.
Test with a local bare repo as the remote. Document it in the README's Privacy section:
the remote must be private, because it describes your home.
```

## 6. Rewrite the locator yourself (learning exercise, no AI code)

```
I'm going to rewrite backend/lastseen/locator.py by hand from spec 010's formulas.
Don't write the implementation. Instead:
1. Explain the current likely() line by line, and where spec 010 changes it (coverage-based negative evidence).
2. Suggest 3 extra tests that would catch a wrong Bayes update.
3. After I paste my version, review it against the tests and the spec, and point out numerical issues.
```

## 7. Port world-api to Spring Boot (optional Java exercise, ADR-0001)

```
Goal: a Spring Boot 4 + JGit implementation of the lastseen HTTP API that passes the existing pytest
HTTP tests (tests/test_api.py and the HTTP parts of test_history.py) when pointed at it via LASTSEEN_API_URL.
Step 1: write specs/015-spring-port/spec.md (scope, non-goals, how the pytest suite runs against it).
Step 2: make the pytest client configurable to hit an external URL (a fixture flag).
Step 3: scaffold spring/ with a Maven wrapper. Use a project-local .mvn/settings.xml pointing at Maven Central,
not the machine's default mirror.
Implement one endpoint group at a time (categories → locations → items → sightings → versions → search).
```

## 8. Phase 6: Google Maps Timeline (spec 024)
```
Read specs/024-google-timeline/spec.md, plan.md and docs/adr/0009-*.md.
1. Hand-write two small invented fixtures, tests/fixtures/timeline-android.json (semanticSegments, "lat°, lng°"
   strings) and timeline-ios.json (bare array, "geo:lat,lng", placeID). Never use a real export in the repo.
2. Write SC-024-02 first (no coordinates in git after import + link) and SC-024-01, red, commit.
3. Implement backend/lastseen/timeline.py (pure parsers), then the mixin, the place links and the suggestion queue.
Accepting a suggestion must go through create_event/run_routine with source "timeline" and the visit's time.
```

## 9. Phase 6: Google Calendar (spec 025)
```
Read specs/025-google-calendar/spec.md and docpilot's reminders-calendar spec (011) and recurrence ADR: the ICS
writer and OAuth helper should be shared. Start with a CalendarClient interface and a fake, the outbox
(SC-025-03/04) and the ICS export (SC-025-06). Then the loopback + PKCE flow with keyring storage, tested
against a fake token endpoint (SC-025-01/02). Request only calendar.app.created unless "Read my calendar" is on.
Put google-auth-oauthlib and keyring in an optional extra ("google"); tests must pass without it.
```

## 10. Phase 7: phone and assistants (spec 026)
```
Read specs/026-phone-and-assistants/spec.md and docs/adr/0010-*.md. Check the current MCP spec version (2026-07-28
changed the transport) and pin a Python SDK release that supports it. Order:
1. the Via: trailer + index column (bump SCHEMA_VERSION), SC-026-05;
2. signed, expiring preview tokens in quick.py;
3. backend/lastseen/mcp_server.py: read-only tools first (readOnlyHint), then preview/apply; no destructive tools;
4. device pairing + a middleware that requires a token for non-loopback requests (SC-026-04);
5. #/go mobile page + manifest + an IndexedDB outbox.
Add README snippets for Claude Desktop (claude_desktop_config.json), Claude Code (claude mcp add) and Gemini CLI
(~/.gemini/settings.json). Never bind to 0.0.0.0 by default and never use tailscale funnel.
```

---

## Iteration 6

The first slice (046 the assistant pack, 047 Get started, 048 retiring the 3D view and photo map) is built. Prompts for
what it left open:

### 11a. Tune the habits on your own data (046 T7, [HAND] first)
```
Read specs/046-assistant-pack/ and backend/lastseen/patterns.py. Run `uv run lastseen context --out /tmp/LASTSEEN.md` on my
data (read only). List every habit in it you think is wrong or missing, with the records that caused it
(`git log --grep` in data/world). Propose threshold changes (MIN_SUPPORT, USUAL_SHARE, WEEKDAY_SHARE, READY_DAYS) as a diff
with before/after counts on my data and on the sample. Don't apply it.
```

### 11a2. Mine your history (049 T6, [HAND] first)
```
Run `uv run lastseen log --out /tmp/log.jsonl` (read only). In a notebook outside the repo, load it with pandas and show:
moves per weekday × hour; for each routine, where its things are 2 h after the way back; pairs of things that move in the
same commit; commits from the journal vs the dashboard. Then propose (as a diff, not applied) how patterns.py could read
commit_log() instead of the logs, with the before/after habits on my data.
```

### 11b. Serve the pack live (with 026)
```
After 026's MCP server exists: add tools `where_is(thing)` (the pack's line for it plus the locator's current answer),
`my_week()`, and `log(sentence)` which runs journal_preview on one line and, only after the client confirms, journal_apply,
with `Via: mcp <hash>` (extend SAFE_VIA). Scenarios first in a new spec 049; never expose undo or delete as tools.
```

One prompt per planned spec in `docs/roadmap.md` ("Iteration 6"). Every one starts the same way, so it's written once here:

```
Read CLAUDE.md, docs/architecture.md (all of "Iteration 5" and "Iteration 6, first slice"), docs/roadmap.md ("Iteration 6"), and
specs/033-lost-mode/ as the model for format: a status line, "### SC-NNN-NN Title" scenarios with
Given/When/Then, "(manual)" on UI-only ones, a plan.md with Decisions and Deviations, a tasks.md with [AI]/[HAND].
Never touch data/ or a running server on :8000; demos use a temp LASTSEEN_DATA. Don't rewrite locator.py:
write any locator change as a [HAND] diff in plan.md. Done means the full `uv run pytest -q`,
`npx tsc -b && npm run build` in web/, and scripts/check-scenarios.sh all pass, the spec's status is done,
and README, roadmap and architecture.md are updated.
```

Then paste the spec's own prompt below. As before, run tests and implementation in separate sessions for the big ones (036, 041).

## 11. Containers (spec 036)
```
Write specs/036-containers/. A container is a thing that holds things (a box, a suitcase, a toolbox): "put the
passport in the travel pouch", then move the pouch, and Find says "In the travel pouch, in your bag".
First write an ADR (next free number, see CLAUDE.md) choosing between:
(a) dynamic parents: a thing's place is "inside <container>" and its location is read through the container's
    last sighting; or
(b) materialised sightings: moving a container also writes a sighting for everything inside, in one commit.
Weigh rebuild = snapshot, the commit index (Items: trailer), undo (ADR-0013), lost mode and the locator.
Include: cycle guards (a box can't go inside itself or its contents), a container can't be lent while it holds
someone else's thing, PARENT_KIND or a new item key, the verbs (e.g. "packed into", "took out of") with
KIND_BY_VERB and undo entries, and whether "In the wash" becomes a container-like place (decide it here; 045 and
042 build on it). The locator's "contents follow the container's belief" is a [HAND] proposal in plan.md.
Scenarios first: moving a box moves what's in it; undo of the move puts both back; a cycle is refused (422);
rebuild equals snapshot with nested containers.
```

## 12. QR labels (spec 037, after 036 and 026)
```
Write specs/037-qr-labels/. Print labels for places and containers; scanning one on the phone opens #/c/<code>
(the place or the box, with "Seen it here" and what's inside). Add an ADR for the code format (short, random,
not guessable from the name; stored in the world repo on the place or item) and for `public_base` in
data/config (the tailnet name; never in git). Vendor a QR encoder as pure TypeScript in web/src/lib/qr.ts (about
300 lines, MIT or public domain, licence header kept), with vitest tests against known vectors; no new npm package.
A print page with print CSS (A4 and Avery-style sheets, 375 px preview). Scenarios: a code resolves after a
rename; an unknown code says so; a label never contains coordinates or the home's address.
```

## 13. Maintenance and consumables (spec 038)
```
Write specs/038-maintenance/. Tasks like "descale the kettle every 8 weeks" that show where the spare filter is,
and consumables (AA batteries, bulbs, filters) with a stock count and restock records. A new append-only log dir
(e.g. maintenance/) with everything CLAUDE.md requires of a log dir (LOG_DIRS, table, SCHEMA_VERSION, snapshot,
WORLD_README, undo), a new commit kind (KINDS, KIND_LABEL in history.py, KIND_BY_VERB) and a Today panel
"Due this week". Stock is netted from uses in a pure helper, not inside usage.py's projection. Non-food only:
no recipes, no expiry of documents (that's docpilot). Scenarios: a task done is one commit and is undoable; the
next due date follows the interval from when it was done; using the last spare says "restock".
```

## 14. Contents and value report (spec 039)
```
Write specs/039-contents-report/. A report for insurance: every thing by room with price, purchase date, serial
and receipt, totals per room and category, "as of" any past date (reuse world_at() time travel), print CSS, and
a CSV from the same rows (extend 035's export, don't fork it). Add `serial`, `warranty_until` and `receipt_ref`
(a photo sha) to `purchase`, left out while empty, editable on the item page. Warranty reminders on Today 30
days before the end. Scenarios: the report at a past commit matches what was there then; archived things are
left out; a thing with no price is listed, not dropped; the report reads nothing outside data/world and blobs.
```

## 15. Plan drawing and templates (spec 041)
```
Write specs/041-plan-drawing-templates/ (040 is hardening; this is the next number). On the map: a Draw mode
that rubber-bands a room or furniture, snapping to the drawn walls and to other boxes (pure maths in
lib/planEdit.ts, vitest); templates for furniture and rooms ("Kitchen with counter and 3 drawers") created in
one commit through a new `create_places` batch and a new verb (e.g. "place: add Kitchen with 4 spots", with a
KIND_BY_VERB entry). Then polish From photos: save a pose as you drag, "Next photo", a rotate dial, say why a
build found no floor or walls, and Undo for a deleted photo. Every box change still carries photo poses
(SC-040-27). Scenarios: a template is one commit and rebuilds; a drawn room never overlaps (or warns, as B-18);
the 375 px plan stays usable (manual).
```

## 16. Trips (spec 042, after 036)
```
Write specs/042-trips/. A trip is a temporary place ("Hotel room, Lisbon", kind virtual, with start and end)
that things can be in, plus a checkout check before you leave: "Phone charger is still in the hotel room".
Decide the lifecycle (an ADR if it needs one): the place archives itself after the trip, but only in a commit
you trigger (no background writes), and things still there make the archive refuse. Reuse 032's unpack and
leaving guard, and 036's containers for the suitcase. Scenarios: a trip's checkout lists what's still there;
ending a trip with things left is refused with their names; a trip's place never reaches Places or pickers
after it ends.
```

## 17. Drag on the plan and where things get lost (spec 043)
```
Write specs/043-plan-drag-and-heat/. Drag a thing from one place to another on the plan (one sighting commit,
Undo in the toast); hit-testing on top of 031's zoom and pan, with a keyboard and a long-press alternative.
A "where things get lost" layer from searches/ records (033): places where searches ended in "found" after
many stops, and places often ruled out. Read only, from the projection; check there are at least a few weeks
of searches before showing it, and say so when there aren't. Scenarios: a drag writes the same commit as Log
where it is; the heat layer counts only live (not undone) searches.
```

## 18. Moving house (spec 044, after 036 and 037)
```
Write specs/044-moving-house/. Two homes for a while: a box manifest (what's in each box, by QR label), boxes
"in the van", and unpacking into the new home's rooms. First an ADR on lifting the single-Home rule
(PROTECTED_LOCATIONS, PARENT_KIND, the "home" root, the plan's one frame). Keep the old home's history readable.
Scenarios: a box's manifest is right after moving it between homes; search answers which home; a rebuild with
two homes equals the snapshot.
```

## 19. Seasonal wardrobe swap (spec 045, after 036)
```
Write specs/045-seasonal-swap/. "Put the winter clothes away": the wardrobe suggests what to box by
wardrobe.season_of() and the garments' seasons, you tick, and one commit moves them into a storage box (a 036
container); the swap back is the same in reverse, from a preview. Laundry: a thing in the wash isn't boxed, it's
listed. Scenarios: a swap is one commit and undoable; nothing worn in the last 14 days is suggested; the swap
back puts each thing where it was before the swap.
```

Not here, on purpose: shared household attribution (a `By:` trailer) goes with 026 (§10); weekday checklists with a
laundry cross-check go inside 025 (§9); "put somewhere unusual?" and the locator changes are [HAND] work for the
owner (§6); Playwright for the *(manual)* scenarios of 027–035 is §4.
