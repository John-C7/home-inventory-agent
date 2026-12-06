import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { useApp } from "../app-context";
import { placeComboOptions } from "../format";
import { applyBody, applyLabel, bulkAddedDone, bulkSummary, editRow, rowLabel, summaryWords, withProblems } from "../lib/bulk";
import { undoCommit } from "../lib/undo";
import type { BulkApplyResult, BulkPreview, BulkRow } from "../types";
import { PlacePicker } from "./PlacePicker";
import { Button, CategorySelect, Combobox, Dialog, Icon, Pill, Segmented } from "./ui";

const MAX_FILE = 2_000_000;
const NO_PLACE = [{ id: "", label: "No place yet" }];
const DUP_CHOICES: { id: BulkRow["action"]; label: string }[] = [
  { id: "merge", label: "Same thing" }, { id: "new", label: "New thing" }, { id: "skip", label: "Leave out" }];

/** "Makita · 89.99 EUR · power, diy": what a file said that the row doesn't show as a field. */
function extras(r: BulkRow): string {
  const price = r.price !== null && r.price !== "" ? `${typeof r.price === "number" ? r.price.toFixed(2) : r.price} ${r.currency ?? "EUR"}` : "";
  return [r.brand, r.model, price, r.purchase_date && `bought ${r.purchase_date}`, r.tags.join(", "),
    r.aliases.length ? `also “${r.aliases.join("”, “")}”` : ""].filter(Boolean).join(" · ");
}

/** Add many (spec 035): type or dictate a list, or pick a CSV file; check the preview; add them all in one commit,
 * with Undo. A wide dialog on a desk, a bottom sheet on a phone. What you typed stays until it's added. */
export function AddManySheet({ open, onClose, pickFile }: { open: boolean; onClose: () => void; pickFile?: boolean }) {
  const { categories, places, changed, fail } = useApp();
  const ids = useId();
  const [text, setText] = useState("");
  const [place, setPlace] = useState("");
  const [file, setFile] = useState<{ name: string; text: string } | null>(null);
  const [preview, setPreview] = useState<BulkPreview | null>(null);
  const [rows, setRows] = useState<BulkRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const summaryRef = useRef<HTMLHeadingElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const placeOptions = useMemo(() => placeComboOptions(places), [places]);
  const summary = useMemo(() => bulkSummary(rows), [rows]);

  useEffect(() => {
    if (!open) return;
    setError("");
    if (pickFile) {
      setPreview(null);
      // the tap that opened this lets it open the file chooser too; if the browser says no, the button is right there
      const t = window.setTimeout(() => { fileInput.current?.focus(); fileInput.current?.click(); }, 60);
      return () => window.clearTimeout(t);
    }
  }, [open, pickFile]);

  useEffect(() => { if (preview) summaryRef.current?.focus(); }, [preview]);

  function reset() {
    setText(""); setPlace(""); setFile(null); setPreview(null); setRows([]); setError("");
  }

  async function readFile(list: FileList | null) {
    const f = list?.[0];
    if (!f) return;
    setError("");
    if (f.size > MAX_FILE) { setError(`${f.name} is bigger than 2 MB. Split it into smaller files, or keep the columns lastseen uses.`); return; }
    try {
      setFile({ name: f.name, text: await f.text() });
    } catch {
      setError(`${f.name} couldn't be read. Is it a CSV file?`);
    }
  }

  async function doPreview(e?: FormEvent) {
    e?.preventDefault();
    if (busy || (!text.trim() && !file)) return;
    setBusy(true);
    setError("");
    try {
      const body = file ? { csv: file.text, location: place || undefined } : { text, location: place || undefined };
      const p = await api.post<BulkPreview>("/api/items/bulk/preview", body);
      setPreview(p);
      setRows(p.rows);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 422 || err.status === 404)) setError(err.detail);
      else fail(err, () => doPreview());
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    if (busy || !preview) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.post<BulkApplyResult>("/api/items/bulk/apply", applyBody(rows));
      const merged = [...new Set(rows.filter((x) => x.action === "merge" && x.duplicate_name).map((x) => x.duplicate_name!))];
      changed(bulkAddedDone({ names: r.items.map((i) => i.name), place: r.place, places: r.places, merged }), {
        scopes: ["items", "categories", "places"],
        // Undo takes back the whole add in one commit: the new things are archived (History can do the same for a day)
        undo: r.added > 0 ? undoCommit(r.commit, ["items", "categories", "places"]) : undefined,
      });
      reset();
      onClose();
    } catch (err) {
      const body = err instanceof ApiError ? (err.body as { rows?: { line: number; index?: number; problem: string }[] } | null) : null;
      if (err instanceof ApiError && err.status === 422 && body?.rows?.length) {
        setRows(withProblems(rows, body.rows));
        setError(err.detail);
        window.setTimeout(() => document.querySelector<HTMLElement>(".bulk-row[data-problem='true'] input")?.focus(), 30);
      } else if (err instanceof ApiError && (err.status === 422 || err.status === 409 || err.status === 404)) setError(err.detail);
      else fail(err, apply);
    } finally {
      setBusy(false);
    }
  }

  const setRow = (i: number, patch: Partial<BulkRow>) => setRows((rs) => rs.map((r, k) => (k === i ? editRow(r, patch) : r)));
  const backToList = () => { setPreview(null); setError(""); window.setTimeout(() => textRef.current?.focus(), 30); };
  const blocked = summary.problems > 0;
  const nothing = summary.add + summary.same === 0;

  return (
    <Dialog open={open} wide title={preview ? "Check and add" : "Add many things"} onClose={onClose} className="bulk-dialog"
      lead={preview ? undefined : "Type or paste a list, or pick a spreadsheet. You'll see every thing before anything is added."}>
      {!preview ? (
        <form className="form" onSubmit={doPreview}>
          <div className="field">
            <label htmlFor={`${ids}-text`}>What's there?</label>
            <textarea id={`${ids}-text`} ref={textRef} className="input bulk-text" rows={4} value={text} disabled={!!file}
              data-autofocus={pickFile ? undefined : ""} placeholder="Type or dictate: drill, spirit level, two extension leads"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void doPreview(); }} />
            <span className="field-hint">Commas, “and” or new lines between things. “Two extension leads” makes two.</span>
          </div>
          <div className="field">
            <label htmlFor={`${ids}-place`}>They're all in… <span className="muted">(optional)</span></label>
            <PlacePicker id={`${ids}-place`} value={place} onChange={setPlace} chips placeholder="Type a place: shelf, garage, desk…" />
            {place && <span><Button size="sm" variant="ghost" onClick={() => setPlace("")}>No place</Button></span>}
          </div>
          <div className="field">
            <span id={`${ids}-file-label`}>Or import a spreadsheet <span className="muted">(CSV)</span></span>
            <div className="bulk-file">
              <label className="btn btn-small file-btn">
                <Icon name="list" size="sm" />{file ? "Another file…" : "Choose a CSV file…"}
                <input ref={fileInput} type="file" className="sr-only" accept=".csv,.tsv,.txt,text/csv,text/plain"
                  aria-describedby={`${ids}-file-label ${ids}-file-hint`}
                  onChange={(e) => { void readFile(e.target.files); e.target.value = ""; }} />
              </label>
              {file && (
                <span className="bulk-file-name">
                  <b>{file.name}</b>
                  <Button size="sm" variant="ghost" onClick={() => setFile(null)}>Remove</Button>
                </span>
              )}
            </div>
            <span id={`${ids}-file-hint`} className="field-hint">
              {file ? "The file is used instead of the list above." : "Columns like name, category, location, tags, price. A Homebox export or lastseen's own CSV works as it is."}
            </span>
          </div>
          {error && <p className="callout warn" role="alert">{error}</p>}
          <div className="form-actions">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button type="submit" variant="primary" busy={busy} disabled={!text.trim() && !file} hint="Type a few things or choose a file">
              Preview
            </Button>
          </div>
        </form>
      ) : (
        <div className="form bulk-preview">
          <div className="bulk-summary">
            <h3 ref={summaryRef} tabIndex={-1} aria-live="polite">{summaryWords(summary)}</h3>
            {preview.location && <span className="small muted">All at {preview.location.phrase} unless a row says otherwise</span>}
          </div>
          {preview.warnings.length > 0 && (
            <ul className="callout plain bulk-warnings">{preview.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
          )}
          {error && <p className="callout warn" role="alert">{error}</p>}
          <ol className="bulk-rows plain">
            {rows.map((r, i) => {
              const skipped = r.action === "skip";
              const problemId = `${ids}-problem-${i}`;
              const more = extras(r);
              return (
                <li key={`${r.line}-${r.copy}-${i}`} className={skipped ? "bulk-row skipped" : "bulk-row"} data-problem={!!r.problem && !skipped}>
                  <div className="bulk-row-head">
                    <span className="small muted">{rowLabel(preview.source, r.line)}{r.qty > 1 && ` · ${r.copy} of ${r.qty}`}</span>
                    {skipped && <span className="bulk-skipped-name">{r.name || "No name"}</span>}
                    {!r.duplicate_of && (
                      <Button size="sm" variant="quiet" className="bulk-skip" onClick={() => setRow(i, { action: skipped ? "new" : "skip" })}
                        aria-label={skipped ? `Put ${r.name || "this row"} back` : `Leave out ${r.name || "this row"}`}>
                        {skipped ? "Put back" : "Leave out"}
                      </Button>
                    )}
                  </div>
                  {r.duplicate_of && (
                    <div className="bulk-dup">
                      <span className="small">Looks like <a href={`#/item/${encodeURIComponent(r.duplicate_of)}`} target="_blank" rel="noreferrer">{r.duplicate_name}</a>, which you have.</span>
                      <Segmented label={`Is ${r.name || "this"} the same as ${r.duplicate_name}?`} options={DUP_CHOICES} value={r.action}
                        onChange={(a) => setRow(i, { action: a })} />
                    </div>
                  )}
                  {!skipped && (
                    <div className="bulk-row-grid">
                      <div className="field">
                        <label htmlFor={`${ids}-name-${i}`}>Name</label>
                        <input id={`${ids}-name-${i}`} className="input" value={r.name} maxLength={120}
                          aria-invalid={!!r.problem || undefined} aria-describedby={r.problem ? problemId : undefined}
                          onChange={(e) => setRow(i, { name: e.target.value })} />
                      </div>
                      {r.action === "new" && (
                        <div className="field">
                          <label htmlFor={`${ids}-cat-${i}`}>Category {r.category_suggested && <Pill tone="accent" title="lastseen guessed this from the name">suggested</Pill>}</label>
                          <CategorySelect id={`${ids}-cat-${i}`} categories={categories} value={r.category ?? ""} emptyLabel="Let lastseen guess"
                            onChange={(c) => setRow(i, { category: c || null })} />
                        </div>
                      )}
                      <div className="field">
                        <label htmlFor={`${ids}-where-${i}`}>{r.action === "merge" ? "Seen at" : "Where"}</label>
                        <Combobox id={`${ids}-where-${i}`} options={placeOptions} leading={NO_PLACE} leadingLabel="" value={r.location ?? ""}
                          onChange={(l) => setRow(i, { location: l || null })} placeholder="No place yet" label={`Where ${r.name || "it"} is`} />
                      </div>
                    </div>
                  )}
                  {!skipped && more && <p className="small muted bulk-extras">{more}</p>}
                  {!skipped && r.problem && <p id={problemId} className="bulk-problem small"><Icon name="alert" size="sm" />{r.problem}</p>}
                  {!skipped && r.note && <p className="small muted">{r.note}</p>}
                </li>
              );
            })}
          </ol>
          <div className="form-actions bulk-actions">
            <Button variant="ghost" icon="back" onClick={backToList}>Edit the list</Button>
            <Button variant="primary" busy={busy} disabled={blocked || nothing} onClick={apply}
              hint={blocked ? `Fix ${summary.problems === 1 ? "the row" : `the ${summary.problems} rows`} marked in red, or leave ${summary.problems === 1 ? "it" : "them"} out` : nothing ? "Every row is left out" : undefined}>
              {applyLabel(summary)}
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  );
}
