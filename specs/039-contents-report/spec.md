# 039: A contents and value report, as of any day

**Repo:** lastseen   **Status:** in progress   **Date:** 2026-12-26
**Depends on:** 001 (purchase), 020 (time travel), 035 (CSV rules, backups), 051 (serial, warranty)
**Decisions:** ADR-0023

## Why
After a burglary or a leak an insurer asks for a list: what you had, where, what it cost, the serial numbers and the
receipts, on the day it happened. lastseen knows all of that, and because every change is a commit it also knows what the
list was last Tuesday. Until now you could only export today's things as a CSV without serials.

## What you get
**Contents and value** (More, or `#/report`): everything you own by room or by category, with what you paid, when, the
serial number, the warranty and the receipt, and totals for each group and for everything. **As of** a date shows what
lastseen had recorded by the end of that day. **Print** gives clean pages: no menus, headings that stay with their rows,
the date and the commit it was made from at the foot. **Download CSV** has the same rows.

It says what it can't: "9 things have no price and aren't in the totals", and lists the pricey ones with no serial or
receipt so you can add them. Money is never converted: two currencies are two totals. The figures are what you paid, not
what replacing it would cost, and the page says so.

**Receipts.** On a thing's page, add a photo of its receipt. It's kept like any other photo, and backups include it.

The same report is `lastseen report` in a terminal and `get_contents_report` for an assistant.

## API
| Call | What |
|---|---|
| `GET /api/report/contents?as_of=2026-11-30&by=room` | `{as_of, commit, at, by, currency_totals, count, priced, unpriced, groups: [{key, name, count, priced, totals, rows}], gaps, left_out}`. `as_of` is a day (`YYYY-MM-DD`), or left out for now. `by` is `room` or `category`. A row has `id, name, brand, model, category, room, place, price, currency, date, serial, warranty_until, warranty_active, retailer, receipt_ref, quantity`. 422 for a day that isn't one or is in the future; 404 `nothing_recorded` before the first change, with `first_day` |
| `GET /api/report/contents.csv?as_of=…` | the same rows, with 035's rules for cells |
| `PATCH /api/items/{id}` | `purchase` also takes `receipt_ref`, the sha of an uploaded photo; 422 `unknown_photo` when it isn't one |
| `lastseen report [--as-of DAY] [--by room\|category] [--csv\|--json] [--out FILE]` | the report as text, CSV or JSON |
| MCP `get_contents_report {as_of?, by?}` | totals, groups and rows, read only |

What counts: things that aren't archived, and are yours. A borrowed thing is left out and counted in `left_out.borrowed`. A
thing you lent is still yours: it's under "Lent out", without saying to whom. Things in the car or a bag are under "Away
from home". A thing never placed is under "No place yet".

## Scenarios

### SC-039-01 Totals per group and per currency
Given things in two rooms with prices in EUR and INR and one without a price
Then  each group and the whole report total each currency on its own, and the unpriced thing is listed, not dropped or counted as 0

### SC-039-02 The report on a past day matches what was there then
Given a thing that was later moved, repriced, renamed and archived, in a room renamed since
When  the report is asked for the day before
Then  it's listed with its old name, price and room

### SC-039-03 A sighting undone since never happened
Given a move that was undone the next day
When  the report is asked for the day of the move
Then  the thing is where it really was

### SC-039-04 Days that can't be
Then  tomorrow and "last week" are 422; a day before the first change is 404 with the first day there is

### SC-039-05 Yours only
Given a borrowed thing, a lent thing, an archived thing and a thing in the car
Then  the borrowed and archived ones are left out (the borrowed one is counted), and the others are under "Lent out" and "Away from home"

### SC-039-06 A receipt is a photo that's kept
Given an uploaded photo set as a thing's receipt
Then  it survives a rebuild, a backup includes it, the orphan scan keeps it, and an unknown one is 422

### SC-039-07 The CSV and the command line say the same
Then  the CSV has one row per thing in the report, guarded against spreadsheet formulas, and `lastseen report --json` equals the API

### SC-039-08 An assistant can read it
Then  `get_contents_report` answers the totals and rows for a day and is marked read only

### SC-039-09 What's missing
Given priced things without a serial or a receipt
Then  `gaps` lists them, dearest first in their currency, and leaves out clothes

### SC-039-10 Reading the report changes nothing
Then  no commit is written and no file outside `data/world` and `data/blobs` is read for it

### SC-039-11 Read, date and print the report in the browser (manual)
Covered by Playwright in `web/e2e/report.spec.ts`, including the print layout.
