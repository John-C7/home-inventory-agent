# 039 plan: contents and value report

| Piece | Where |
|---|---|
| The report, now or on a past day; totals, groups, gaps and CSV | `backend/lastseen/report.py` (`ReportMixin`), ADR-0023 |
| `purchase.receipt_ref`, checked like any photo | `service.py`, `api.py` (`PurchaseIn`) |
| Receipts in backups and safe from the orphan scan | `backup.py` (`referenced_blobs`) |
| `GET /api/report/contents`, `.csv`; `lastseen report`; MCP `get_contents_report` | `api.py`, `cli.py`, `agent_tools.py` |
| Its words, pure + vitest | `web/src/lib/report.ts` |
| The page, and the receipt field on a thing | `web/src/pages/Report.tsx`, `ItemPage.tsx` |
| What paper hides, for every page | `web/src/styles/utilities.css` (`@media print`, `.no-print`) |

## Decisions
- **What you paid, and nothing else.** No resale or replacement value: lastseen doesn't know them.
- **The page is the printout.** The browser prints it or saves a PDF, so there's no PDF writer to look after.
- **Empty columns go.** A serial column with nothing in it only makes the table narrower.

## Deviations
- Receipts are photos only. A PDF receipt belongs in docpilot, which keeps documents.
