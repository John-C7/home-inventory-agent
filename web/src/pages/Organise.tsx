import { useState } from "react";
import { api, useApi } from "../api";
import { useApp, type UndoSpec } from "../app-context";
import { Async, Button, Chip, Count, EmptyState, Pill, Skeleton } from "../components/ui";
import { ago } from "../format";
import { costWords } from "../lib/lost";
import { gotBackDone, putBackDone } from "../lib/loans";
import { seenLine } from "../lib/answer";
import { archivedDone, placeWords, sightingDone, usedDone, woreDone } from "../lib/copy";
import type { Scope } from "../lib/refresh";
import { useTitle } from "../lib/route";
import { dedupeOrganiseQueues } from "../lib/settings";
import { undoArchive, undoCommit, undoPatch, useGate } from "../lib/undo";
import { readPref, writePref } from "../lib/theme";
import type { Item, Organise, PutBackResult, ReminderItem, RemindersResponse, SearchCostSuggestion } from "../types";

const byCommit = (scopes: Scope[]) => (r: unknown) => undoCommit((r as { commit?: string | null } | undefined)?.commit, scopes);

export function OrganisePage() {
  useTitle("Organise");
  const { openLog, changed, fail } = useApp();
  const q = useApi<Organise>("/api/organise", ["items", "uses", "categories", "places"]);
  const rem = useApi<RemindersResponse>("/api/reminders", ["items", "uses", "places"]);
  const gate = useGate();
  const [kept, setKept] = useState<Record<string, number>>(() => keptCosts());

  /** One write per row at a time; every one of them has Undo (spec 028). */
  function run(key: string, fn: () => Promise<unknown>, message: string, scopes: Scope[], undo?: (result: unknown) => UndoSpec | undefined) {
    void gate.run(key, async () => {
      try {
        const result = await fn();
        changed(message, { scopes, undo: undo?.(result) });
      } catch (e) {
        fail(e, () => run(key, fn, message, scopes, undo));
      }
    });
  }
  const busy = gate.busy;
  const queues = q.data ? dedupeOrganiseQueues(rem.data?.items, q.data.stale) : null;
  const headerTotal = q.data && queues ? total(q.data, kept, queues.activeReminders.length, queues.dedupedStale.length) : 0;

  return (
    <div className="page">
      <header className="page-head"><h1>Organise</h1>
        {q.data && <span className="muted">{headerTotal === 0 ? "Everything is tidy." : `${headerTotal} things to tidy`}</span>}</header>

      <Async q={q} skeleton={<div className="queues"><Skeleton variant="answer" count={4} label="Loading what to tidy" /></div>}>{(data) => {
        const { activeReminders, dedupedStale } = queues ?? dedupeOrganiseQueues(rem.data?.items, data.stale);
        return (
        <div className="queues">
          {activeReminders.length > 0 && (
            <RemindersPanel rows={activeReminders} busy={busy} hiddenCount={rem.data?.hidden_count}
              onRestock={(r) => run(`restock:${r.item_id}`, () => api.post(`/api/items/${encodeURIComponent(r.item_id)}/stock`, { delta: 1 }),
                `Restocked ${r.item_name} (+1)`, ["items", "uses", "places"],
                () => r.quantity != null ? ({
                  run: () => api.post(`/api/items/${encodeURIComponent(r.item_id)}/stock`, { quantity: r.quantity }),
                  done: `Put ${r.item_name} stock back to ${r.quantity}`,
                  scopes: ["items", "uses", "places"],
                }) : undefined)}
              onReturn={(r) => r.loan_id && run(`return:${r.loan_id}`,
                () => api.post<{ commit: string | null; phrase: string }>(`/api/loans/${encodeURIComponent(r.loan_id!)}/return`, {}),
                gotBackDone(r.item_name, "its place"), ["items", "uses", "places"], byCommit(["items", "uses", "places"]))}
              onConfirm={(r) =>
                r.location_id &&
                run(
                  `confirm:${r.kind}:${r.item_id}`,
                  () => api.post<{ commit: string | null }>("/api/sightings", { item: r.item_id, location: r.location_id }),
                  sightingDone(r.item_name, r.location_phrase ?? "the same place"),
                  ["items", "uses", "places"],
                  byCommit(["items", "uses", "places"]),
                )
              }
              onSnooze={(r) =>
                run(
                  `snooze:${r.kind}:${r.item_id}`,
                  () => api.post("/api/reminders/snooze", { kind: r.kind, item_id: r.item_id, hours: 168 }),
                  `Snoozed ${r.item_name} for 7 days`,
                  ["items", "uses", "places"],
                  () => ({
                    run: () => api.post("/api/reminders/snooze", { kind: r.kind, item_id: r.item_id, clear: true }),
                    done: `Unsnoozed ${r.item_name}`,
                    scopes: ["items", "uses", "places"],
                  }),
                )
              }
              onMove={(r) => openLog(r.item_id, r.item_name, "moved")} />
          )}
          <OutOfPlace rows={data.out_of_place} busy={busy}
            onPut={(rows, key) => run(key, () => api.post<PutBackResult>("/api/put-back", key === "put:all" ? {} : { items: rows.map((r) => r.id) }),
              putBackDone(rows.map((r) => ({ name: r.name, phrase: r.home_place?.phrase ?? "where it lives" }))), ["items"], byCommit(["items"]))} />
          <section className="panel">
            <h2 className="panel-title">Never placed <Count n={data.never_placed.length} /></h2>
            {data.never_placed.length === 0 ? <EmptyState inline icon="check" title="Every item has a last-seen place." /> : (
              <ul className="queue">
                {data.never_placed.map((i) => (
                  <li key={i.id}><a href={`#/item/${i.id}`}>{i.name}</a>
                    <Button size="sm" onClick={() => openLog(i.id, i.name, "moved")}>Log where it is</Button></li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel">
            <h2 className="panel-title">Not seen or used for {data.stale_days}+ days <Count n={dedupedStale.length} /></h2>
            {dedupedStale.length === 0 ? <EmptyState inline icon="check" title="Everything was seen recently." /> : (
              <ul className="queue">
                {dedupedStale.map((i) => (
                  <li key={i.id}>
                    <span><a href={`#/item/${i.id}`}>{i.name}</a>{i.importance === "critical" && <> <Pill tone="crit">critical</Pill></>}
                      <span className="muted small"> {i.location?.phrase} · {seenLine(i.last_seen?.at, i.last_touched)}</span></span>
                    <span className="row">
                      <Button size="sm" busy={busy(i.id)} onClick={() => run(i.id,
                        () => api.post("/api/sightings", { item: i.id, location: i.last_seen!.location }),
                        sightingDone(i.name, i.location?.phrase ?? "the same place"), ["items"], byCommit(["items"]))}>Still there</Button>
                      <Button size="sm" variant="ghost" onClick={() => openLog(i.id, i.name, "moved")}>Moved…</Button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel">
            <h2 className="panel-title">Uncategorised <Count n={data.uncategorised.length} /></h2>
            {data.uncategorised.length === 0 ? <EmptyState inline icon="check" title="Everything has a category." /> : (
              <ul className="queue">
                {data.uncategorised.map(({ item, suggestions }) => (
                  <li key={item.id}>
                    <a href={`#/item/${item.id}`}>{item.name}</a>
                    <span className="chips">
                      {suggestions.length ? suggestions.map((s) => (
                        <Chip key={s.category} disabled={busy(item.id)} onClick={() => run(item.id,
                          () => api.patch(`/api/items/${item.id}`, { category: s.category }),
                          `Put ${item.name} in ${s.path.join(" › ")}`, ["items", "categories"],
                          () => ({ ...undoPatch(item.id, { category: item.category }, item.name), scopes: ["items", "categories"] }))}>{s.path.join(" › ")}</Chip>
                      )) : <a className="small" href={`#/item/${item.id}`}>Pick a category →</a>}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel">
            <h2 className="panel-title">Possible duplicates <Count n={data.duplicates.length} /></h2>
            {data.duplicates.length === 0 ? <EmptyState inline icon="check" title="No near-identical names." /> : (
              <ul className="queue">
                {data.duplicates.map(({ a, b, similarity }) => (
                  <DuplicateRow key={`${a.id}-${b.id}`} a={a} b={b} similarity={similarity} busy={busy(`dupe:${a.id}-${b.id}`)}
                    onArchive={(keep, other) => run(`dupe:${a.id}-${b.id}`, () => api.del(`/api/items/${other.id}`),
                      `Kept ${keep.name}, archived the other ${other.name}`, ["items"], () => undoArchive(other.id, other.name))} />
                ))}
              </ul>
            )}
          </section>

          <SearchTimes rows={costRows(data, kept)} busy={busy} onKeep={(r) => setKept(keepCost(r))}
            onUpdate={(r) => run(`cost:${r.location}`,
              () => api.patch(`/api/locations/${encodeURIComponent(r.location)}`, { search_cost_s: r.observed_s }),
              `${r.phrase} now takes about ${costWords(r.observed_s)} to search`, ["places", "items"],
              () => ({ run: () => api.patch(`/api/locations/${encodeURIComponent(r.location)}`, { search_cost_s: r.own_s }),
                done: `${r.phrase} is back to ${costWords(r.current_s)}${r.own_s === null ? " (from its furniture)" : ""}`,
                scopes: ["places", "items"] }))} />

          <section className="panel">
            <h2 className="panel-title">Not used for {data.unused_days}+ days <Count n={data.unused.length} /></h2>
            <p className="muted small">Things you track usage for, and clothes. Keep, lend, sell or donate? Archiving keeps the history.</p>
            {data.unused.length === 0 ? <EmptyState inline icon="check" title="Everything gets used." /> : (
              <ul className="queue">
                {data.unused.map((i) => (
                  <li key={i.id}>
                    <span><a href={`#/item/${i.id}`}>{i.name}</a>
                      <span className="muted small"> {i.last_used ? `last ${i.garment ? "worn" : "used"} ${ago(i.last_used)}` : i.garment ? "never worn" : "never used"}</span></span>
                    <span className="row">
                      {i.garment ? (
                        <Button size="sm" busy={busy(`use:${i.id}`)} onClick={() => run(`use:${i.id}`, () => api.post("/api/wardrobe/wear", { items: [i.id] }),
                          woreDone([i.name]), ["uses", "items"], byCommit(["uses", "items"]))}>
                          Wore it today</Button>
                      ) : (
                        <Button size="sm" busy={busy(`use:${i.id}`)} onClick={() => run(`use:${i.id}`, () => api.post("/api/uses", { items: [i.id] }),
                          usedDone([i.name]), ["uses"], byCommit(["uses"]))}>
                          Used it today</Button>
                      )}
                      <Button size="sm" variant="ghost" busy={busy(i.id)} onClick={() => run(i.id, () => api.del(`/api/items/${i.id}`), archivedDone(i.name),
                        ["items"], () => undoArchive(i.id, i.name))}>Archive</Button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
        );
      }}</Async>
    </div>
  );
}

/** Two things with near-identical names (spec 032): which one stays, where each one is, and Swap to keep the
 * other. Archiving keeps its history and has Undo. */
function DuplicateRow({ a, b, similarity, busy, onArchive }: {
  a: Item; b: Item; similarity: number; busy: boolean; onArchive: (keep: Item, other: Item) => void;
}) {
  const [keepFirst, setKeepFirst] = useState(true);
  const keep = keepFirst ? a : b;
  const other = keepFirst ? b : a;
  const where = (i: Item) => i.location ? `${i.location.phrase}${i.last_seen ? `, ${ago(i.last_seen.at)}` : ""}` : "never placed";
  return (
    <li className="dupe">
      <span className="dupe-text">
        <span><a href={`#/item/${a.id}`}>{a.name}</a> ≈ <a href={`#/item/${b.id}`}>{b.name}</a>
          <span className="muted small"> {similarity}% alike</span></span>
        <span className="muted small">Keep: {where(keep)} · Archive: {where(other)}</span>
      </span>
      <span className="row">
        <Button size="sm" variant="ghost" busy={busy} onClick={() => onArchive(keep, other)}
          aria-label={`Keep ${keep.name} (${where(keep)}) and archive ${other.name} (${where(other)})`}>
          Keep “{keep.name}”, archive the other</Button>
        <button type="button" className="link-btn" onClick={() => setKeepFirst((k) => !k)}
          aria-label={`Keep ${other.name} (${where(other)}) instead`}>Swap</button>
      </span>
    </li>
  );
}

const KEPT_KEY = "lastseen.keptSearchTimes";

/** "Keep 20 s" (spec 033) hides a suggestion on this device: {place: the time you kept}. A new time set on the
 * place, or a suggestion for a different time, shows again. Read and written in try/catch (private windows). */
function keptCosts(): Record<string, number> {
  try {
    const v = JSON.parse(readPref(KEPT_KEY) ?? "{}");
    return v && typeof v === "object" ? v : {};
  } catch {
    return {};
  }
}

function keepCost(r: SearchCostSuggestion): Record<string, number> {
  const next = { ...keptCosts(), [r.location]: r.current_s };
  try { writePref(KEPT_KEY, JSON.stringify(next)); } catch { /* this session only */ }
  return next;
}

const costRows = (d: Organise, kept: Record<string, number>) =>
  (d.search_cost_suggestions ?? []).filter((r) => kept[r.location] !== r.current_s);

/** What finished lost-mode searches say a place takes to search, where it's far from the time set (spec 033). */
function SearchTimes({ rows, busy, onUpdate, onKeep }: {
  rows: SearchCostSuggestion[]; busy: (key: string) => boolean;
  onUpdate: (r: SearchCostSuggestion) => void; onKeep: (r: SearchCostSuggestion) => void;
}) {
  return (
    <section className="panel">
      <h2 className="panel-title">Search times <Count n={rows.length} /></h2>
      <p className="muted small">From your searches in lost mode. lastseen looks first where it's likely and quick to look, so a
        right time puts the right place first.</p>
      {rows.length === 0 ? <EmptyState inline icon="check" title="Every place's search time matches your searches so far." /> : (
        <ul className="queue">
          {rows.map((r) => (
            <li key={r.location}>
              <span className="cost-row-text">
                <span><b>{r.phrase}</b> takes about {costWords(r.observed_s)} to search, not the {costWords(r.current_s)} set.</span>
                <span className="muted small">{r.samples} searches{r.own_s === null ? " · the time comes from its furniture" : ""}</span>
              </span>
              <span className="row">
                <Button size="sm" busy={busy(`cost:${r.location}`)} onClick={() => onUpdate(r)}>Update to {costWords(r.observed_s)}</Button>
                <Button size="sm" variant="ghost" onClick={() => onKeep(r)} title="Hide this on this device">Keep {costWords(r.current_s)}</Button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Things with a home that were last seen somewhere else for more than an hour (spec 034), grouped by where they live:
 * Put back on a row, or everything at once. Both are one commit with Undo. */
function OutOfPlace({ rows, busy, onPut }: {
  rows: Organise["out_of_place"]; busy: (key: string) => boolean;
  onPut: (rows: Organise["out_of_place"], key: string) => void;
}) {
  return (
    <section className="panel out-of-place">
      <div className="panel-head">
        <h2 className="panel-title">Out of place <Count n={rows.length} /></h2>
        {rows.length > 1 && (
          <Button size="sm" variant="primary" icon="home" busy={busy("put:all")} onClick={() => onPut(rows, "put:all")}>
            Put everything back</Button>
        )}
      </div>
      <p className="muted small">Things that have a home and were last seen somewhere else for more than an hour. Give a thing a
        home with Lives at on its page.</p>
      {rows.length === 0 ? <EmptyState inline icon="check" title="Everything that has a home is at home." /> : (
        <ul className="queue">
          {rows.map((r) => (
            <li key={r.id}>
              <span className="oop-text">
                <a href={`#/item/${r.id}`}>{r.name}</a>
                <span className="muted small"> {r.location?.phrase ?? "somewhere"} · {ago(r.since)}</span>
                <span className="small oop-home">lives {placeWords(r.home_place)}</span>
              </span>
              <Button size="sm" busy={busy(`put:${r.id}`)} onClick={() => onPut([r], `put:${r.id}`)}
                aria-label={`Put ${r.name} back ${placeWords(r.home_place, "to")}`}>Put back</Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function RemindersPanel({ rows, busy, onRestock, onReturn, onConfirm, onSnooze, onMove, hiddenCount }: {
  rows: ReminderItem[]; busy: (key: string) => boolean;
  onRestock: (r: ReminderItem) => void; onReturn: (r: ReminderItem) => void;
  onConfirm: (r: ReminderItem) => void; onSnooze: (r: ReminderItem) => void;
  onMove: (r: ReminderItem) => void; hiddenCount?: number;
}) {
  const tone = (k: ReminderItem["kind"]) => k === "overdue_loan" || k === "low_stock" ? "crit" : "warn";
  const badge = (k: ReminderItem["kind"]) => ({
    overdue_loan: "overdue", low_stock: "low stock", checkup_due: "check-up",
    warranty_expiring: "warranty", out_of_place: "out of place",
  }[k]);
  return (
    <section className="panel reminders-panel">
      <div className="panel-head">
        <h2 className="panel-title">Reminders &amp; check-ups <Count n={rows.length} /></h2>
        {(hiddenCount ?? 0) > 0 && <a className="small muted" href="#/settings">{hiddenCount} hidden · Settings</a>}
      </div>
      <ul className="queue">
        {rows.map((r) => (
          <li key={`${r.kind}:${r.item_id}`}>
            <span className="oop-text">
              <span><Pill tone={tone(r.kind)}>{badge(r.kind)}</Pill> <a href={`#/item/${r.item_id}`}>{r.title}</a></span>
              <span className="muted small">{r.detail}</span>
            </span>
            <span className="row wrap">
              {r.kind === "overdue_loan" && (
                <>
                  {r.loan_id && (
                    <Button size="sm" variant="primary" busy={busy(`return:${r.loan_id}`)} onClick={() => onReturn(r)}>Got it back</Button>
                  )}
                  <a className="btn btn-ghost btn-small" href={`#/item/${r.item_id}`}>Open item</a>
                </>
              )}
              {r.kind === "low_stock" && (
                <Button size="sm" busy={busy(`restock:${r.item_id}`)} onClick={() => onRestock(r)}>+1 Restock</Button>
              )}
              {r.link && <a className="btn btn-small" href={r.link} target="_blank" rel="noopener noreferrer">Buy again</a>}
              {r.kind === "checkup_due" && (
                <>
                  {r.location_id && (
                    <Button
                      size="sm"
                      busy={busy(`confirm:${r.kind}:${r.item_id}`)}
                      onClick={() => onConfirm(r)}
                      aria-label={`Confirm ${r.item_name} is still at ${r.location_phrase ?? "its place"}`}
                    >
                      Still there
                    </Button>
                  )}
                  <Button size="sm" variant={r.location_id ? "ghost" : undefined} onClick={() => onMove(r)}>
                    Check / Log…
                  </Button>
                </>
              )}
              {r.kind === "warranty_expiring" && (
                <a className="btn btn-small" href={`#/item/${r.item_id}`}>Open item</a>
              )}
              <Button
                size="sm"
                variant="ghost"
                busy={busy(`snooze:${r.kind}:${r.item_id}`)}
                onClick={() => onSnooze(r)}
                aria-label={`Snooze ${r.item_name} reminder for 7 days`}
              >
                Snooze 7d
              </Button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function total(
  d: Organise,
  kept: Record<string, number> = {},
  activeReminders = 0,
  dedupedStaleCount = d.stale.length,
): number {
  return (
    activeReminders +
    (d.out_of_place?.length ?? 0) +
    d.never_placed.length +
    dedupedStaleCount +
    d.uncategorised.length +
    d.duplicates.length +
    d.unused.length +
    costRows(d, kept).length
  );
}
