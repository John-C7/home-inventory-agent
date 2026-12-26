# ADR-0023: A report as of a day reads git at that day's last commit

**Status:** accepted   **Date:** 2026-12-26   **Spec:** 039

## Context
An insurance report has to say what was in the home on a given day. The projection only knows now. The history has two
clocks: when something happened (`seen_at`) and when it was recorded (the commit).

## Options
1. **Replay the logs** up to a `seen_at`. Gives places as they really were, but names, prices and rooms aren't in logs.
2. **Read the tree at the last commit made by the end of that day.** One `ls-tree` and one `cat-file --batch`, everything
   consistent with itself, and the report can name its commit, which anyone with the repo can check.
3. **Save a snapshot each month.** Another copy of the truth, and never the day you need.

## Decision
Option 2, the same reading as History's "Where everything was" (020). The day is the local calendar day. A sighting taken
back since counts as never having happened, as it does there. The page says "what lastseen had recorded by the end of that
day", because a price typed in today isn't in last month's report.

Money is summed per currency and never converted: a rate would be a guess, and would make the past report change.

## Consequences
- No new table, log or schema bump.
- After `lastseen archive --squash` there's only one commit: days before it answer `nothing_recorded`. The bundle it wrote has the rest.
- `receipt_ref` is a photo like the others, so backups and the orphan scan had to learn about it.

## Revisit when
Someone needs replacement values, or a report in one currency.
