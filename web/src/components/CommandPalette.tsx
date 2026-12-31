import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api } from "../api";
import { useApp } from "../app-context";
import { sightingDone } from "../lib/copy";
import { undoCommit } from "../lib/undo";
import { undoHomes } from "./QuickLog";
import { buildPaletteRows, PALETTE_TARGETS, type PaletteHit, type PaletteQuick, type PaletteRow, type PaletteTarget } from "../lib/palette";
import { SHORTCUT_LIST } from "../lib/shortcuts";
import type { QuickResult, SearchResponse } from "../types";
import { Kbd } from "./ui/Card";
import { Dialog } from "./ui/Dialog";
import { Icon, type IconName } from "./ui/Icon";

const LOAN_INTENTS = new Set(["lend", "borrow", "loan_return", "home"]);

const SECTION: Record<PaletteRow["kind"], string> = { quick: "Log it", lost: "Look for it", item: "Things", add: "New", nav: "Go to or do" };
const ICON: Record<string, IconName> = {
  find: "search", today: "today", map: "map", lists: "list", events: "event", wardrobe: "shirt", catalog: "catalog", shoes: "shoe", desk: "desk", items: "box", places: "home",
  categories: "tag", organise: "sparkle", history: "history", log: "plus", new: "plus", settings: "gear", help: "keyboard",
};

/** Ctrl/⌘+K (spec 027): type a few words; the first row is the quick log when it's ready, then the
 * things that match (↵ open, ⇧↵ Seen it here, ⌥↵ Moved it…), then "add it", then pages and actions. */
export function CommandPalette({ open, onClose, onTarget }: {
  open: boolean; onClose: () => void; onTarget: (t: PaletteTarget) => void;
}) {
  const { navigate, changed, fail, openLog, openAddItem } = useApp();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<PaletteHit[]>([]);
  const [quick, setQuick] = useState<PaletteQuick | null>(null);
  /** "the bag", "desk": a place card answer becomes "Open the place: In your bag" (spec 030) */
  const [place, setPlace] = useState<PaletteTarget | null>(null);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const listId = useId();

  useEffect(() => {
    if (!open) return;
    setQuery(""); setHits([]); setQuick(null); setPlace(null); setActive(0);
  }, [open]);

  useEffect(() => {
    const q = query.trim();
    const mine = ++seq.current;
    if (!q) { setHits([]); setQuick(null); setPlace(null); return; }
    const t = window.setTimeout(() => {
      api.get<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}&limit=6`)
        .then((r) => {
          if (mine !== seq.current) return;
          setHits(r.results);
          setPlace(r.place ? { id: `place:${r.place.id}`, label: `Open the place: ${r.place.phrase}`, hash: r.place.href, keywords: q } : null);
        })
        .catch(() => { if (mine === seq.current) { setHits([]); setPlace(null); } });
      api.post<QuickResult>("/api/quick", { text: q })
        .then((r) => mine === seq.current && setQuick({ text: q, intent: r.intent, summary: r.summary, ready: r.ready, navigate: r.navigate }))
        .catch(() => mine === seq.current && setQuick(null));
    }, 150);
    return () => window.clearTimeout(t);
  }, [query]);

  const rows = useMemo(() => buildPaletteRows({ query, quick, hits, targets: place ? [place, ...PALETTE_TARGETS] : PALETTE_TARGETS }),
    [query, quick, hits, place]);
  useEffect(() => { setActive(0); }, [rows.length, query]);

  async function run(row: PaletteRow, mod: { shift?: boolean; alt?: boolean } = {}) {
    if (busy) return;
    if (row.kind === "lost") {                       // lost mode (spec 033): nothing is written until you look
      onClose();
      navigate(row.hash);
      return;
    }
    if (row.kind === "quick") {
      setBusy(true);
      try {
        const r = await api.post<QuickResult>("/api/quick", { text: row.text, apply: true });
        onClose();
        // homes and loans (spec 034) say what happened in their own words; a home is undone by putting the old one back
        changed(LOAN_INTENTS.has(r.intent) && r.done ? r.done : `Logged: ${r.summary}`,
          { undo: r.intent === "home" ? undoHomes(r) : undoCommit(r.commit) });
      } catch (e) {
        fail(e);
      } finally {
        setBusy(false);
      }
      return;
    }
    if (row.kind === "item") {
      const { item, location } = row.hit;
      if (mod.shift && location && !location.deleted) {
        setBusy(true);
        try {
          const r = await api.post<{ commit: string | null }>("/api/sightings", { item: item.id, location: location.id });
          onClose();
          changed(sightingDone(item.name, location.phrase), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
        } catch (e) {
          fail(e);
        } finally {
          setBusy(false);
        }
        return;
      }
      onClose();
      if (mod.alt) openLog(item.id, item.name, "moved");
      else navigate(`#/item/${item.id}`);
      return;
    }
    onClose();
    if (row.kind === "add") openAddItem({ name: row.name });
    else if (row.target.hash) navigate(row.target.hash);
    else onTarget(row.target);
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const n = rows.length;
      if (n) setActive((a) => (a + (e.key === "ArrowDown" ? 1 : -1) + n) % n);
    } else if (e.key === "Enter" && rows[active]) {
      e.preventDefault();
      void run(rows[active], { shift: e.shiftKey, alt: e.altKey });
    } else if (e.key === "Home" && !query) {
      setActive(0);
    }
  }

  const activeId = rows[active] ? `${listId}-${active}` : undefined;
  return (
    <Dialog open={open} title="Search, log or go anywhere" onClose={onClose} className="palette">
      <div className="palette-input-row">
        <Icon name="search" />
        <input className="palette-input" data-autofocus role="combobox" aria-expanded="true" aria-controls={listId}
          aria-activedescendant={activeId} aria-autocomplete="list" aria-label="Search, log or go anywhere"
          placeholder="keys in the key bowl · charger · Map" autoComplete="off" spellCheck={false}
          value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKey} />
        {busy && <span className="spin" aria-label="Saving" />}
      </div>
      <ul className="palette-list" id={listId} role="listbox" aria-label="Results">
        {rows.map((r, i) => {
          const section = i === 0 || rows[i - 1].kind !== r.kind ? SECTION[r.kind] : null;
          const icon: IconName = r.kind === "quick" ? "check" : r.kind === "lost" ? "search" : r.kind === "item" ? "pin"
            : r.kind === "add" ? "plus" : ICON[r.target.id] ?? "arrow";
          return [
            section && <li key={`s-${r.kind}`} className="palette-section" role="presentation">{section}</li>,
            <li key={r.id} id={`${listId}-${i}`} role="option" aria-selected={i === active} className="palette-row"
              onMouseEnter={() => setActive(i)} onMouseDown={(e) => e.preventDefault()}
              onClick={(e) => void run(r, { shift: e.shiftKey, alt: e.altKey })}>
              <Icon name={icon} />
              <span className="palette-main">
                <span className="palette-label">{r.label}</span>
                {r.kind === "item" && <span className="palette-hint">{r.hint}</span>}
              </span>
              {r.kind === "nav" && r.target.kbd ? <Kbd keys={r.target.kbd} />
                : i === active ? <Kbd keys={["↵"]} /> : <span />}
            </li>,
          ];
        })}
      </ul>
      <p className="palette-foot" aria-hidden="true">
        <span><kbd className="kbd">↑</kbd> <kbd className="kbd">↓</kbd> move</span>
        <span><kbd className="kbd">↵</kbd> open or log</span>
        <span><kbd className="kbd">⇧</kbd><kbd className="kbd">↵</kbd> seen it here</span>
        <span><kbd className="kbd">⌥</kbd><kbd className="kbd">↵</kbd> moved it…</span>
        <span><kbd className="kbd">Esc</kbd> close</span>
      </p>
    </Dialog>
  );
}

export function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} title="Keyboard shortcuts" onClose={onClose}
      lead="Single keys work when you're not typing in a field.">
      <dl className="shortcut-list">
        {SHORTCUT_LIST.map((s) => (
          <div key={s.label} style={{ display: "contents" }}>
            <dt>{s.keys.map((k) => <kbd key={k} className="kbd">{k}</kbd>)}</dt>
            <dd>{s.label}</dd>
          </div>
        ))}
      </dl>
    </Dialog>
  );
}
