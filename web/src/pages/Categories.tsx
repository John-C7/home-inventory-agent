import { useEffect, useId, useState } from "react";
import { api, ApiError, useApi } from "../api";
import { useApp } from "../app-context";
import { Async, Button, ConfirmDialog, Count, Dialog, InlineAdd, MenuButton, PromptDialog, Skeleton } from "../components/ui";
import { flatCategories } from "../components/ui/CategorySelect";
import { useMedia } from "../lib/media";
import { clampNumber, rangeProblem } from "../lib/numbers";
import { useTitle } from "../lib/route";
import type { Category } from "../types";

const SLOTS: { id: string; label: string }[] = [
  { id: "", label: "As its parent" }, { id: "top", label: "Top" }, { id: "bottom", label: "Bottom" },
  { id: "outer", label: "Outer layer" }, { id: "shoes", label: "Shoes" }, { id: "extra", label: "Extra" },
];
const SLOT_WORDS: Record<string, string> = Object.fromEntries(SLOTS.filter((s) => s.id).map((s) => [s.id, s.label.toLowerCase()]));

type Save = (body: Record<string, unknown>, message: string) => Promise<boolean>;

/** A number that's saved on blur (spec 040/032): out of range shows why and is saved as the nearest allowed value;
 * blank means "inherit"; `scale` turns 0–1 into a percentage. */
function NumberField({ value, inherited, min, max, step, unit, label, scale = 1, whole, onSave }: {
  value: number | null; inherited: number | null; min: number; max: number; step: number; unit: string; label: string;
  scale?: number; whole?: boolean; onSave: (v: number | null) => Promise<boolean>;
}) {
  const shown = (v: number | null) => (v === null ? "" : String(Math.round(v * scale)));
  const [raw, setRaw] = useState(shown(value));
  const id = useId();
  useEffect(() => { setRaw(shown(value)); }, [value]);     // the saved value changed (here or elsewhere)
  const problem = rangeProblem(raw, min, max, unit);
  return (
    <span className="num-field">
      <input id={id} className="input small num" type="number" min={min} max={max} step={step} inputMode="numeric"
        value={raw} placeholder={inherited === null ? "–" : shown(inherited)} aria-label={label}
        aria-invalid={problem ? true : undefined} aria-describedby={problem ? `${id}-p` : undefined}
        onChange={(e) => setRaw(e.target.value)}
        onBlur={async () => {
          const c = clampNumber(raw, min, max);
          if (c === undefined) { setRaw(shown(value)); return; }
          const v = c === null ? null : (whole || scale !== 1 ? Math.round(c) : c) / scale;
          setRaw(shown(v));
          if (v !== value && !(await onSave(v))) setRaw(shown(value));
        }} />
      {problem && <span id={`${id}-p`} className="field-problem" role="status">{problem}</span>}
    </span>
  );
}

function useCategoryActions(c: Category) {
  const { changed, fail } = useApp();
  const save: Save = async (body, message) => {
    try {
      await api.patch(`/api/categories/${c.id}`, body);
      changed(message, { scopes: ["categories", "items"] });
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  };
  return save;
}

/** The fields of one category: keywords, how long things stay put, a quick look, and for clothing the slot and
 * how many wears before a wash. Shared by the table row and the phone card. */
function Fields({ c, depth, clothing, save, labelled }: { c: Category; depth: number; clothing: boolean; save: Save; labelled?: boolean }) {
  const wrap = (label: string, node: React.ReactNode) => labelled
    ? <label className="field cat-field"><span>{label}</span>{node}</label> : <td className="num">{node}</td>;
  const keywords = (
    <input className="input small" defaultValue={c.keywords.join(", ")} key={c.keywords.join()}
      placeholder={depth === 0 ? "–" : "words that suggest it"} aria-label={`${c.name} keywords`}
      onBlur={(e) => {
        const next = e.target.value.split(",").map((k) => k.trim()).filter(Boolean);
        if (next.join() !== c.keywords.join()) void save({ keywords: next }, `${c.name}: keywords updated`);
      }} />
  );
  const slot = c.slot ?? "";
  return (
    <>
      {labelled ? <label className="field cat-field"><span>Keywords</span>{keywords}</label> : <td>{keywords}</td>}
      {wrap("Stays put (hours)", <NumberField value={c.stickiness_hours} inherited={c.effective.stickiness_hours} min={1} max={8760} step={1}
        unit=" h" whole label={`${c.name} stays put (hours)`}
        onSave={(v) => save({ stickiness_hours: v }, v === null ? `${c.name}: stays put as long as its parent` : `${c.name}: stays put for ${v} ${v === 1 ? "hour" : "hours"}`)} />)}
      {wrap("Quick look finds it (%)", <NumberField value={c.search_recall} inherited={c.effective.search_recall} min={0} max={100} step={5}
        unit="%" scale={100} label={`${c.name} found on a quick look (%)`}
        onSave={(v) => save({ search_recall: v }, `${c.name}: a quick look finds it ${v === null ? "as often as its parent" : `${Math.round(v * 100)}% of the time`}`)} />)}
      {clothing ? (
        <>
          {wrap("Slot", (
            <select className="select small-select" value={slot} aria-label={`${c.name} wardrobe slot`}
              onChange={(e) => void save({ slot: e.target.value || null },
                e.target.value ? `${c.name}: worn as ${SLOT_WORDS[e.target.value]}` : `${c.name}: slot as its parent`)}>
              {SLOTS.map((s) => <option key={s.id} value={s.id}>{s.id === "" && c.effective.slot ? `As its parent (${SLOT_WORDS[c.effective.slot]})` : s.label}</option>)}
            </select>
          ))}
          {wrap("Wash after (wears)", <NumberField value={c.wash_after_wears ?? null} inherited={c.effective.wash_after_wears} min={0} max={100} step={1}
            unit=" wears" whole label={`${c.name}: wash after how many wears`}
            onSave={(v) => save({ wash_after_wears: v }, v === null ? `${c.name}: washed as often as its parent`
              : v === 0 ? `${c.name}: no wash reminders` : `${c.name}: wash after ${v} ${v === 1 ? "wear" : "wears"}`)} />)}
        </>
      ) : !labelled ? <><td className="num muted">–</td><td className="num muted">–</td></> : null}
    </>
  );
}

/** ⋯ for a category: Rename, Move under…, Delete (which says why it can't). */
function CategoryMenu({ c, all, save }: { c: Category; all: Category[]; save: Save }) {
  const { changed } = useApp();
  const [renaming, setRenaming] = useState(false);
  const [moving, setMoving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [problem, setProblem] = useState("");
  const [parent, setParent] = useState(c.parent ?? "");
  const moveId = useId();
  // Not itself or anything inside it (a category can't be inside itself), and at most three levels deep.
  const inside = new Set<string>();
  const collect = (n: Category) => { inside.add(n.id); n.children.forEach(collect); };
  collect(c);
  const depthOf = (path: string[]) => path.length;
  const targets = flatCategories(all).filter((x) => !inside.has(x.id) && depthOf(x.path) < 3);
  return (
    <>
      <MenuButton label={`More for ${c.name}`} actions={[
        { label: "Rename", icon: "edit", onSelect: () => setRenaming(true) },
        { label: "Move under…", icon: "arrow", onSelect: () => { setParent(c.parent ?? ""); setMoving(true); } },
        ...(c.id === "other" ? [] : [{ label: "Delete", icon: "trash" as const, danger: true, onSelect: () => { setProblem(""); setDeleting(true); } }]),
      ]} />
      <PromptDialog open={renaming} onClose={() => setRenaming(false)} title={`Rename “${c.name}”`} label="Name" defaultValue={c.name}
        confirmLabel="Rename" maxLength={60}
        onConfirm={async (name) => { if (name !== c.name && !(await save({ name }, `Renamed ${c.name} to ${name}`))) throw new Error("not renamed"); }} />
      <Dialog open={moving} onClose={() => setMoving(false)} title={`Move “${c.name}”`}>
        <form className="form" onSubmit={async (e) => {
          e.preventDefault();
          const to = parent || null;
          if (to === (c.parent ?? null)) { setMoving(false); return; }
          const label = to ? flatCategories(all).find((x) => x.id === to)?.label : "the top level";
          if (await save({ parent: to }, `Moved ${c.name} under ${label}`)) setMoving(false);
        }}>
          <label className="field" htmlFor={moveId}><span>Put it under</span>
            <select id={moveId} className="select" value={parent} data-autofocus onChange={(e) => setParent(e.target.value)}>
              <option value="">The top level</option>
              {targets.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
            </select>
          </label>
          <p className="muted small">Its things and subcategories move with it, and it takes its new parent's settings where it has none.</p>
          <div className="form-actions">
            <Button variant="ghost" onClick={() => setMoving(false)}>Cancel</Button>
            <Button type="submit" variant="primary">Move it</Button>
          </div>
        </form>
      </Dialog>
      <ConfirmDialog open={deleting} onClose={() => setDeleting(false)} danger title={`Delete “${c.name}”?`} confirmLabel="Delete the category"
        body={<>
          <p>Things are never deleted with it: a category can only go once it's empty.</p>
          {problem && <p className="error" role="alert">{problem}</p>}
        </>}
        onConfirm={async () => {
          try {
            await api.del(`/api/categories/${c.id}`);
            changed(`Deleted the category ${c.name}`, { scopes: ["categories"] });
          } catch (e) {
            setProblem(e instanceof ApiError ? e.detail : String(e));      // "Clothing isn't empty: move its 4 things and 1 subcategory first."
            throw e;
          }
        }} />
    </>
  );
}

function AddSub({ c }: { c: Category }) {
  const { changed, fail } = useApp();
  return (
    <InlineAdd label="Subcategory" placeholder="Name" onAdd={async (name) => {
      try {
        await api.post("/api/categories", { name, parent: c.id });
        changed(`Added ${name} under ${c.name}`, { scopes: ["categories"] });
      } catch (e) {
        fail(e);
        throw e;
      }
    }} />
  );
}

function Row({ c, depth, clothing, all }: { c: Category; depth: number; clothing: boolean; all: Category[] }) {
  const save = useCategoryActions(c);
  const isClothing = clothing || c.id === "clothing";
  return (
    <>
      <tr className={depth === 0 ? "cat-top" : ""}>
        <td style={{ paddingLeft: `${0.75 + depth * 1.25}rem` }}>
          <span className="cat-name">
            <a href={`#/items?category=${c.id}`}><b>{c.name}</b></a> <Count n={c.item_count} label={`${c.item_count} items`} />
          </span>
        </td>
        <Fields c={c} depth={depth} clothing={isClothing} save={save} />
        <td className="cat-actions">
          <span className="row">
            {depth < 2 && <AddSub c={c} />}
            <CategoryMenu c={c} all={all} save={save} />
          </span>
        </td>
      </tr>
      {c.children.map((ch) => <Row key={ch.id} c={ch} depth={depth + 1} clothing={isClothing} all={all} />)}
    </>
  );
}

/** Below 560 px: one card per category that opens to its settings (spec 032). */
function CategoryCard({ c, depth, clothing, all }: { c: Category; depth: number; clothing: boolean; all: Category[] }) {
  const save = useCategoryActions(c);
  const isClothing = clothing || c.id === "clothing";
  return (
    <>
      <li className="cat-card" style={{ marginLeft: `${depth * 0.75}rem` }}>
        <details>
          <summary>
            <span className="cat-name"><b>{c.name}</b> <Count n={c.item_count} label={`${c.item_count} items`} /></span>
            <span className="muted small">stays put {c.effective.stickiness_hours} h · quick look {Math.round(c.effective.search_recall * 100)}%</span>
          </summary>
          <div className="cat-card-body">
            <Fields c={c} depth={depth} clothing={isClothing} save={save} labelled />
            <div className="row between">
              <a className="small" href={`#/items?category=${c.id}`}>See its things</a>
              <span className="row">{depth < 2 && <AddSub c={c} />}<CategoryMenu c={c} all={all} save={save} /></span>
            </div>
          </div>
        </details>
      </li>
      {c.children.map((ch) => <CategoryCard key={ch.id} c={ch} depth={depth + 1} clothing={isClothing} all={all} />)}
    </>
  );
}

export function CategoriesPage() {
  useTitle("Categories");
  const { changed, fail } = useApp();
  const phone = useMedia("(max-width: 559.98px)");
  // Its own request (not the app-wide list), so a failed load shows what went wrong and Try again.
  const q = useApi<Category[]>("/api/categories", ["categories", "items"]);
  return (
    <div className="page">
      <header className="page-head">
        <h1>Categories</h1>
        <InlineAdd label="Category" placeholder="Name" onAdd={async (name) => {
          try {
            await api.post("/api/categories", { name });
            changed(`Added ${name}`, { scopes: ["categories"] });
          } catch (e) {
            fail(e);
            throw e;
          }
        }} />
      </header>
      <p className="page-lead">Categories give things behaviour. <b>Stays put</b> is how many hours things like this
        usually stay where you left them (keys: 12, passports: 720). <b>Quick look finds it</b> is how often a glance at
        the right place spots it (small things are easy to miss). Clothing also has a <b>slot</b> for outfit suggestions and
        <b> wash after</b>, the wears before laundry reminds you. Blank values come from the parent, shown in grey.</p>
      <Async q={q} skeleton={<Skeleton variant="list" count={8} label="Loading the categories" />}>{(categories) => phone ? (
        <ul className="cat-cards">{categories.map((c) => <CategoryCard key={c.id} c={c} depth={0} clothing={false} all={categories} />)}</ul>
      ) : (
        <div className="table-wrap">
          <table className="table cats">
            <thead><tr><th>Category</th><th>Keywords</th><th className="num">Stays put (h)</th>
              <th className="num">Quick look finds it (%)</th><th className="num">Slot</th><th className="num">Wash after (wears)</th><th /></tr></thead>
            <tbody>{categories.map((c) => <Row key={c.id} c={c} depth={0} clothing={false} all={categories} />)}</tbody>
          </table>
        </div>
      )}</Async>
    </div>
  );
}
