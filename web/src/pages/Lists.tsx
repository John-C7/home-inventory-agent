import { useId, useState } from "react";
import { api, useApi } from "../api";
import { useApp, type UndoSpec } from "../app-context";
import { ItemPicker } from "../components/ItemPicker";
import { PlacePicker } from "../components/PlacePicker";
import { Async, Button, ConfirmDialog, EmptyState, ErrorState, IconButton, MenuButton, Pill, Skeleton } from "../components/ui";
import { ago, findPlace, pct } from "../format";
import { namesLine, packDone, placeWords } from "../lib/copy";
import { useTitle } from "../lib/route";
import type { Scope } from "../lib/refresh";
import { undoCommit, useGate } from "../lib/undo";
import type { Checklist, Item } from "../types";

/** A write and its message. Answers whether it worked, so a form or your ticks are cleared only then. */
type Run = (fn: () => Promise<unknown>, message: string | ((r: unknown) => string), opts?: {
  scopes?: Scope[]; undo?: (r: unknown) => UndoSpec | undefined;
}) => Promise<boolean>;

const byCommit = (scopes: Scope[]) => (r: unknown) => undoCommit((r as { commit?: string | null } | undefined)?.commit, scopes);
const MOVE: Scope[] = ["lists", "items"];

export function ListsPage() {
  useTitle("Lists");
  const { changed, fail } = useApp();
  const lists = useApi<Checklist[]>("/api/lists", ["lists", "items"]);
  const items = useApi<Item[]>("/api/items", ["items"]);       // one request for every list's "+ Add a thing"
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [target, setTarget] = useState("bag");
  const [saving, setSaving] = useState(false);

  const run: Run = async (fn, message, opts = {}) => {
    const scopes = opts.scopes ?? ["lists"];
    try {
      const r = await fn();
      changed(typeof message === "function" ? message(r) : message, { scopes, undo: opts.undo?.(r) });
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  };

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (saving || !name.trim()) return;
    setSaving(true);
    const ok = await run(() => api.post("/api/lists", { name: name.trim(), target: target || undefined, items: [] }), `Created the list ${name.trim()}`);
    setSaving(false);
    if (ok) { setCreating(false); setName(""); }              // a refused name stays in the field
  }

  return (
    <div className="page lists-page">
      <header className="page-head">
        <h1>Lists</h1>
        <Button variant={creating ? "ghost" : "primary"} icon={creating ? undefined : "plus"} aria-expanded={creating}
          onClick={() => setCreating((c) => !c)}>{creating ? "Cancel" : "New list"}</Button>
      </header>
      <p className="page-lead">Checklists for leaving the house, travel or the gym. Each row shows where the thing is now.
        Tick what goes in, then <b>Pack ticked</b>: one change for everything you ticked, so “where's my…?” stays right.</p>
      {items.error && !items.data && (
        <ErrorState inline error={items.error} onRetry={items.reload} title="Your things didn't load, so you can't add them to a list yet" />
      )}

      {creating && (
        <form className="panel form" onSubmit={create}>
          <div className="field-row">
            <label className="field"><span>Name</span>
              <input className="input" required maxLength={60} value={name} placeholder="Gym bag" autoFocus onChange={(e) => setName(e.target.value)} /></label>
            <div className="field"><label htmlFor="new-list-target">Packs into</label>
              <PlacePicker id="new-list-target" value={target} onChange={setTarget} /></div>
          </div>
          <div className="form-actions"><Button type="submit" variant="primary" busy={saving} disabled={!name.trim()} hint="Name it first">Create list</Button></div>
        </form>
      )}

      <Async q={lists} skeleton={<div className="lists"><Skeleton variant="answer" count={2} /></div>}>{(data) => data.length === 0 ? (
        <EmptyState icon="list" title="No lists yet" actions={!creating && <Button variant="primary" icon="plus" onClick={() => setCreating(true)}>New list</Button>}>
          <p>Try “Leaving the house”: keys, wallet, earbuds. Each row shows where the thing is now.</p>
        </EmptyState>
      ) : (
        <div className="lists">
          {data.map((l) => <ListCard key={l.id} l={l} all={items.data ?? null} run={run} />)}
        </div>
      )}</Async>
    </div>
  );
}

function ListCard({ l, all, run }: { l: Checklist; all: Item[] | null; run: Run }) {
  const { places } = useApp();
  const id = useId();
  const gate = useGate();
  const missing = l.rows.filter((r) => !r.at_target);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [adding, setAdding] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [confirmAll, setConfirmAll] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState(l.name);
  const [editTarget, setEditTarget] = useState(l.target ?? "");
  const [unpacking, setUnpacking] = useState<string | null>(null);
  const [unpackTo, setUnpackTo] = useState("");
  const live = [...ticked].filter((i) => missing.some((r) => r.item.id === i));   // a row that got packed elsewhere drops out
  const targetPlace = findPlace(places, l.target);
  const words = targetPlace ? { kind: targetPlace.kind, name: targetPlace.name, phrase: targetPlace.phrase } : l.target_view ? { phrase: l.target_view.phrase } : null;
  const nameOf = (iid: string) => l.rows.find((r) => r.item.id === iid)?.item.name ?? iid;
  const untickedCritical = missing.filter((r) => r.importance === "critical" && !ticked.has(r.item.id));

  const toggle = (iid: string) => setTicked((t) => {
    const n = new Set(t);
    if (n.has(iid)) n.delete(iid); else n.add(iid);
    return n;
  });

  /** Pack what you ticked: one commit, with Undo. */
  async function pack() {
    await gate.run("pack", async () => {
      const ids = live;
      const ok = await run(() => api.post(`/api/lists/${l.id}/pack`, { items: ids }),
        packDone(ids.map(nameOf), words), { scopes: MOVE, undo: byCommit(MOVE) });
      if (ok) setTicked(new Set());                      // a failed pack keeps your ticks
    });
  }

  async function unpack(iid: string) {
    await gate.run(`unpack:${iid}`, async () => {
      const row = l.rows.find((r) => r.item.id === iid);
      const to = unpackTo && unpackTo !== row?.unpack_to?.id ? unpackTo : undefined;
      const ok = await run(() => api.post(`/api/lists/${l.id}/unpack`, { items: [iid], to }),
        (r) => {
          const m = (r as { moves?: { name: string; to_phrase: string }[] }).moves?.[0];
          return m ? `Unpacked ${m.name} → ${m.to_phrase}` : `Unpacked ${nameOf(iid)}`;
        }, { scopes: MOVE, undo: byCommit(MOVE) });
      if (ok) setUnpacking(null);
    });
  }

  function remove(iid: string) {
    const before = l.items;
    void gate.run(`remove:${iid}`, () => run(() => api.patch(`/api/lists/${l.id}`, { items: l.items.filter((x) => x !== iid) }),
      `Took ${nameOf(iid)} off ${l.name}`, {
        undo: () => ({ run: () => api.patch(`/api/lists/${l.id}`, { items: before }), done: `${nameOf(iid)} is back on ${l.name}`, scopes: ["lists"] }),
      }));
  }

  async function saveEdit(e: React.FormEvent) {
    e.preventDefault();
    await gate.run("edit", async () => {
      const ok = await run(() => api.patch(`/api/lists/${l.id}`, { name: editName.trim(), target: editTarget || null }),
        `Saved the list ${editName.trim()}`, { scopes: MOVE });
      if (ok) setEditing(false);
    });
  }

  return (
    <section className="panel checklist" aria-labelledby={`${id}-name`}>
      <header className="checklist-head">
        <div className="checklist-title">
          <h2 id={`${id}-name`} className="panel-title">{l.name}</h2>
          <span className="muted small">packs {placeWords(words, "to")}</span>
        </div>
        <MenuButton label={`More for ${l.name}`} actions={[
          { label: "Edit name and place", icon: "edit", onSelect: () => { setEditName(l.name); setEditTarget(l.target ?? ""); setEditing(true); } },
          { label: "Delete the list", icon: "trash", danger: true, onSelect: () => setDeleting(true) },
        ]} />
      </header>

      {editing && (
        <form className="card-well form" onSubmit={saveEdit}>
          <label className="field"><span>Name</span>
            <input className="input" required maxLength={60} value={editName} autoFocus onChange={(e) => setEditName(e.target.value)} /></label>
          <div className="field"><label htmlFor={`${id}-target`}>Packs into</label>
            <PlacePicker id={`${id}-target`} value={editTarget} onChange={setEditTarget} /></div>
          <div className="form-actions">
            <Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
            <Button type="submit" variant="primary" busy={gate.busy("edit")} disabled={!editName.trim()} hint="Name it first">Save</Button>
          </div>
        </form>
      )}

      <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={l.total} aria-valuenow={l.ready}
        aria-label={`${l.ready} of ${l.total} ready`}>
        <span style={{ width: `${l.total ? (l.ready / l.total) * 100 : 0}%` }} />
      </div>

      {l.rows.length === 0 ? <EmptyState inline title="Nothing on this list yet. Add the first thing below." /> : (
        <ul className="check-rows">
          {l.rows.map((r) => {
            const where = r.not_found_at_target
              // you looked there since (spec 030): unticked, so Pack puts it back on the list
              ? <span className="row-missed">not found {placeWords(words)} · checked {ago(r.not_found_at_target.at)}</span>
              : r.at_target ? `${placeWords(words)}`.replace(/^./, (c) => c.toUpperCase())
              : r.last_seen ? `${r.item.location?.phrase ?? "a deleted place"} · ${ago(r.last_seen.at)}` : "never placed";
            const likely = !r.at_target && r.likely[0] && r.likely[0].location !== r.last_seen?.location
              ? ` · likely ${r.likely[0].phrase} ${pct(r.likely[0].p)}` : "";
            return (
              <li key={r.item.id} className={r.at_target ? "done" : ticked.has(r.item.id) ? "ticked" : undefined}>
                {r.at_target ? (
                  <div className="check-row static">
                    <span className="check-done" aria-hidden="true">✓</span>
                    <span className="cr-text">
                      <span className="cr-name">{r.item.name}{r.importance === "critical" && <> <Pill tone="crit">critical</Pill></>}</span>
                      <span className="cr-where">{where}</span>
                    </span>
                  </div>
                ) : (
                  <label className="check-row">
                    <input type="checkbox" checked={ticked.has(r.item.id)} onChange={() => toggle(r.item.id)} />
                    <span className="cr-text">
                      <span className="cr-name">{r.item.name}{r.importance === "critical" && <> <Pill tone="crit">critical</Pill></>}</span>
                      <span className="cr-where">{where}{likely}</span>
                    </span>
                  </label>
                )}
                <span className="cr-actions">
                  {r.at_target && (
                    <Button size="sm" aria-expanded={unpacking === r.item.id} onClick={() => {
                      setUnpacking(unpacking === r.item.id ? null : r.item.id);
                      setUnpackTo(r.unpack_to?.id ?? "");
                    }}>Unpack</Button>
                  )}
                  <a className="icon-btn cr-open" href={`#/item/${r.item.id}`} aria-label={`Open ${r.item.name}`} title={`Open ${r.item.name}`}>›</a>
                  <IconButton icon="close" label={`Take ${r.item.name} off ${l.name}`} onClick={() => remove(r.item.id)} />
                </span>
                {unpacking === r.item.id && (
                  <form className="unpack-form card-well" onSubmit={(e) => { e.preventDefault(); void unpack(r.item.id); }}>
                    <div className="field"><label htmlFor={`${id}-unpack-${r.item.id}`}>Where did {r.item.name} go?</label>
                      <PlacePicker id={`${id}-unpack-${r.item.id}`} value={unpackTo} onChange={setUnpackTo} itemId={r.item.id} chips
                        placeholder={r.unpack_to ? `Back to ${r.unpack_to.phrase}` : "Type a place"} /></div>
                    <div className="form-actions">
                      <Button variant="ghost" onClick={() => setUnpacking(null)}>Cancel</Button>
                      <Button type="submit" variant="primary" busy={gate.busy(`unpack:${r.item.id}`)} disabled={!unpackTo && !r.unpack_to}
                        hint="Say where it went">{!unpackTo || unpackTo === r.unpack_to?.id ? "Put it back" : "Put it there"}</Button>
                    </div>
                  </form>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <div className="list-add">
        <ItemPicker id={`list-add-${l.id}`} value={adding} exclude={l.items} items={all} label={`Add a thing to ${l.name}`} placeholder="+ Add a thing…"
          onChange={(iid, name) => {
            setAdding("");
            if (iid) void run(() => api.patch(`/api/lists/${l.id}`, { items: [...l.items, iid] }), `Added ${name} to ${l.name}`);
          }} />
      </div>

      <footer className="checklist-foot">
        <span className="ready"><b>Ready {l.ready}/{l.total}</b>{missing.length > 0 && <span className="muted small"> · {missing.length} to go</span>}</span>
        {missing.length > 0 ? (
          <span className="row">
            {live.length < missing.length && (
              <button type="button" className="link-btn" onClick={() => setTicked(new Set(missing.map((r) => r.item.id)))}>Tick all</button>
            )}
            <Button size="sm" disabled={!l.target} onClick={() => setConfirmAll(true)}>Mark all {missing.length} as packed</Button>
            <Button variant="primary" busy={gate.busy("pack")} disabled={!live.length || !l.target}
              hint={!l.target ? "Say where this list packs into first (⋯ › Edit)" : "Tick what you packed"} onClick={() => void pack()}>
              Pack ticked ({live.length})</Button>
          </span>
        ) : l.total > 0 ? <span className="small muted">Everything's packed.</span> : null}
      </footer>

      <ConfirmDialog open={confirmAll} onClose={() => setConfirmAll(false)} title={`Mark all ${missing.length} as packed?`}
        confirmLabel={`Mark all ${missing.length} as packed`}
        body={<>
          <p>This says {namesLine(missing.map((r) => r.item.name), 6)} {missing.length === 1 ? "is" : "are"} {placeWords(words)} now.</p>
          {untickedCritical.length > 0 && <p className="error">You haven't ticked {namesLine(untickedCritical.map((r) => r.item.name))}, marked critical. Only confirm if {untickedCritical.length === 1 ? "it's" : "they're"} really in.</p>}
        </>}
        onConfirm={async () => {
          const ok = await gate.run("pack", async () => {
            const done = await run(() => api.post(`/api/lists/${l.id}/pack?all=1`, {}), packDone(missing.map((r) => r.item.name), words),
              { scopes: MOVE, undo: byCommit(MOVE) });
            if (done) setTicked(new Set());
            return done;
          });
          if (ok === false) throw new Error("not packed");
        }} />
      <ConfirmDialog open={deleting} onClose={() => setDeleting(false)} danger title={`Delete the list “${l.name}”?`}
        confirmLabel="Delete the list"
        body={`The things on it stay where they are, and the list stays in the history. You can't bring the list back from here.`}
        onConfirm={async () => { if (!(await run(() => api.del(`/api/lists/${l.id}`), `Deleted the list ${l.name}`))) throw new Error("not deleted"); }} />
    </section>
  );
}
