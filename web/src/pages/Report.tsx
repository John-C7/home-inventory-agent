import { useState } from "react";
import { useApi } from "../api";
import { Button, EmptyState, ErrorState, Icon, Segmented, Skeleton } from "../components/ui";
import { dayLong, money, when } from "../format";
import { bought, csvHref, leftOut, missingLine, reportDay, things, totalsLine } from "../lib/report";
import { setParam, useTitle } from "../lib/route";
import type { ContentsReport, ReportGroup } from "../types";

const localToday = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };

/** What you own, where it is and what it cost, now or as of a past day, ready to print (spec 039). */
export function ReportPage({ params }: { params: URLSearchParams }) {
  useTitle("Contents report");
  const today = localToday();
  const [day, setDayState] = useState(() => reportDay(params.get("as_of"), today));
  const [by, setByState] = useState<"room" | "category">(() => (params.get("by") === "category" ? "category" : "room"));
  const [receipts, setReceipts] = useState(false);
  const setDay = (v: string | null) => { const d = reportDay(v, today); setDayState(d); setParam("as_of", d); };
  const setBy = (v: "room" | "category") => { setByState(v); setParam("by", v === "room" ? null : v); };
  const q = useApi<ContentsReport>(`/api/report/contents?by=${by}${day ? `&as_of=${day}` : ""}`, ["items", "places", "categories"]);
  const rep = q.error ? undefined : q.data;
  const withReceipt = rep?.groups.flatMap((g) => g.rows).filter((r) => r.receipt_ref) ?? [];

  const rows = rep?.groups.flatMap((g) => g.rows) ?? [];
  // a column nobody filled in yet is only white space
  const cols: Cols = { serial: rows.some((r) => r.serial), bought: rows.some((r) => r.date || r.retailer || r.receipt_ref), warranty: rows.some((r) => r.warranty_until) };

  return (
    <div className="page report-page">
      <header className="page-head no-print">
        <h1>Contents report</h1>
        <div className="page-actions">
          <a className="btn" href={csvHref(day)} download><Icon name="download" />CSV</a>
          <Button variant="primary" onClick={() => window.print()} disabled={!rep?.count}>Print or save as PDF</Button>
        </div>
      </header>
      <p className="page-lead no-print">Everything you own with what you paid, for your insurer or your own records. Pick a past day to see it as it was then.</p>
      <div className="report-controls no-print">
        <label className="field"><span>As of</span>
          <input className="input" type="date" max={today} value={day ?? today} onChange={(e) => setDay(e.target.value)} /></label>
        {day && <Button variant="ghost" onClick={() => setDay(null)}>Back to today</Button>}
        <Segmented options={[{ id: "room", label: "By room" }, { id: "category", label: "By category" }]} value={by} onChange={setBy} label="Group by" />
        {withReceipt.length > 0 && (
          <label className="check"><input type="checkbox" checked={receipts} onChange={(e) => setReceipts(e.target.checked)} />Add the receipt photos</label>
        )}
      </div>
      {q.error ? <ErrorState error={q.error} title="No report for that day" onRetry={q.reload} />
        : !rep ? <Skeleton variant="page" label="Adding up your things" />
        : rep.count === 0 ? (
          <EmptyState icon="box" title="Nothing to report yet" actions={<a className="btn btn-primary" href="#/items">Go to Items</a>}>
            <p>Add things and what they cost, and they show up here.</p>
          </EmptyState>
        ) : (
          <article className="report" aria-label={`Contents on ${dayLong(rep.as_of)}`} aria-busy={q.loading || undefined}>
            <header className="report-head">
              <p className="report-title">Home contents, {dayLong(rep.as_of)}</p>
              <p className="report-total tabular">{totalsLine(rep.currency_totals)}</p>
              <p className="muted">{things(rep.count)}, {rep.priced} with a price. This is what you paid, not what they'd sell for or cost to replace today.{" "}
                {leftOut(rep)}</p>
              {!rep.today && <p className="muted">As lastseen had it recorded by the end of that day.</p>}
            </header>
            {rep.gaps.length > 0 && (
              <details className="report-gaps no-print">
                <summary>{things(rep.gaps.length)} an insurer may ask more about</summary>
                <ul>
                  {rep.gaps.map((g) => (
                    <li key={g.id}><a href={`#/item/${g.id}`}>{g.name}</a> <span className="muted small">{money(g.price, g.currency)}, {missingLine(g.missing)}</span></li>
                  ))}
                </ul>
              </details>
            )}
            {rep.groups.map((g) => <Group key={g.key} group={g} by={by} cols={cols} />)}
            {receipts && withReceipt.length > 0 && (
              <section className="report-receipts" aria-label="Receipts">
                <h2>Receipts</h2>
                <div className="receipt-grid">
                  {withReceipt.map((r) => (
                    <figure key={r.id}><img src={`/api/photos/${r.receipt_ref}`} alt={`Receipt for ${r.name}`} /><figcaption>{r.name}</figcaption></figure>
                  ))}
                </div>
              </section>
            )}
            <footer className="report-foot small muted">
              From lastseen's own history, at commit <code>{rep.commit.slice(0, 10)}</code> of {when(rep.at)}. Made {when(rep.made_at)}.
            </footer>
          </article>
        )}
    </div>
  );
}

interface Cols { serial: boolean; bought: boolean; warranty: boolean }

function Group({ group, by, cols }: { group: ReportGroup; by: "room" | "category"; cols: Cols }) {
  return (
    <section className="report-group" aria-label={group.name}>
      <div className="report-group-head">
        <h2>{group.name}</h2>
        <p className="tabular"><span className="muted">{things(group.count)}</span> <strong>{group.priced ? totalsLine(group.totals) : "no prices"}</strong></p>
      </div>
      <table className="table report-table">
        <thead><tr><th>Thing</th><th>{by === "room" ? "Kept" : "Room"}</th>{cols.serial && <th className="serial">Serial</th>}
          {cols.bought && <th>Bought</th>}{cols.warranty && <th>Warranty</th>}<th className="num">Paid</th></tr></thead>
        <tbody>
          {group.rows.map((r) => {
            const make = [r.brand, r.model].filter(Boolean).join(" ");
            const where = by === "room" ? r.place : [r.room, r.place].filter(Boolean).join(" › ");
            const how = bought(r);
            return (
              <tr key={r.id}>
                <td><a href={`#/item/${r.id}`}>{r.name}</a>{r.quantity !== null && r.quantity !== 1 && ` × ${r.quantity}`}{make && <span className="muted report-sub">{make}</span>}</td>
                <td data-label={by === "room" ? "Kept" : "Room"}>{where}</td>
                {cols.serial && <td data-label="Serial">{r.serial && <code>{r.serial}</code>}</td>}
                {cols.bought && <td data-label="Bought">{how}{r.receipt_ref && <span className="report-sub"><a href={`/api/photos/${r.receipt_ref}`} target="_blank" rel="noreferrer">Receipt kept</a></span>}</td>}
                {cols.warranty && <td data-label="Warranty">{r.warranty_until && `${r.warranty_active ? "to" : "ended"} ${bought({ date: r.warranty_until, retailer: null })}`}</td>}
                <td className="num tabular">{r.price === null ? <span className="muted">no price</span> : money(r.price, r.currency)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
