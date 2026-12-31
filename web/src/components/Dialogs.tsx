import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { useApp, type AddItemInit } from "../app-context";
import { findPlace } from "../format";
import { addedDone, archivedDone, checkDone, sightingDone } from "../lib/copy";
import { isStale, normalise } from "../lib/quicklog";
import type { Near } from "../lib/suggest";
import { undoCommit, undoContainerPut, useGate } from "../lib/undo";
import type { Category, Digitised, Item, QuickResult, Suggestion } from "../types";
import { ItemPicker } from "./ItemPicker";
import { PhotoPick } from "./PhotoPick";
import { PlacePicker } from "./PlacePicker";
import { ProductFields } from "./ProductFields";
import { typed } from "../lib/product";
import { Button, CategorySelect, Chip, Dialog, flatCategories } from "./ui";

function localNow(): string {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

/** One photo to send with a form: take it or choose it, see it, take it off again (spec 054). */
function PhotoField({ file, onFile }: { file: File | null; onFile: (f: File | null) => void }) {
  const [url, setUrl] = useState("");
  const [shown, setShown] = useState(true);
  useEffect(() => {
    setShown(true);
    if (!file) { setUrl(""); return; }
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return (
    <div className="photo-field">
      {file && url && (shown ? <img className="photo-peek" src={url} alt="The photo you picked" onError={() => setShown(false)} /> : <span className="small">{file.name}</span>)}
      <PhotoPick size="sm" label={file ? "Another…" : "Choose…"} onPick={(f) => onFile(f[0])} />
      {file && <Button size="sm" variant="ghost" onClick={() => onFile(null)}>Remove</Button>}
    </div>
  );
}

export function LogSightingDialog({ open, onClose, itemId, itemName, mode, near, text }: {
  open: boolean; onClose: () => void; itemId?: string; itemName?: string; mode?: "seen" | "moved"; near?: Near[];
  /** what to put in the "Or type it" line (Find's "Log where it is now", spec 030) */
  text?: string;
}) {
  const { places, changed, fail, openAddItem } = useApp();
  const [item, setItem] = useState(itemId ?? "");
  const [name, setName] = useState(itemName ?? "");
  const [location, setLocation] = useState("");
  const [at, setAt] = useState(localNow());
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [typed, setTyped] = useState("");
  const [reading, setReading] = useState<QuickResult | null>(null);
  const seq = useRef(0);

  useEffect(() => {
    if (open) {
      setItem(itemId ?? "");
      setName(itemName ?? "");
      setLocation("");
      setAt(localNow());
      setNote("");
      setFile(null);
      setTyped(text ? `${text} ` : "");
      setReading(null);
    }
  }, [open, itemId, itemName, text]);

  // "or type it: glasses on the sofa": the quick-log parser fills in What and Where (spec 029).
  useEffect(() => {
    const q = normalise(typed);
    if (!q) { setReading(null); return; }
    const mine = ++seq.current;
    const t = setTimeout(() => {
      api.post<QuickResult>("/api/quick", { text: q }).then((r) => {
        if (mine !== seq.current) return;
        setReading(r);
        if (r.intent === "seen" && r.place) setLocation(r.place.id);
        else if (r.intent === "seen" && r.container) setLocation("");
        const only = r.intent === "seen" && r.item_ids.length === 1 ? r.items.find((i) => i.match?.id === r.item_ids[0])?.match : undefined;
        if (only) { setItem(only.id); setName(only.name); }
      }).catch(() => mine === seq.current && setReading(null));
    }, 200);
    return () => clearTimeout(t);
  }, [typed]);

  async function applyTyped() {
    const text = normalise(typed);
    if (!text || busy) return;
    setBusy(true);
    try {
      // This dialog logs where a thing is: "used watch" read here mustn't log a use instead.
      const read = reading && !isStale(reading, typed) ? reading : await api.post<QuickResult>("/api/quick", { text });
      if (read.intent !== "seen") {
        setReading(read);
        return;
      }
      const r = await api.post<QuickResult>("/api/quick", { text, apply: true });
      const undo =
        r.container && r.commit && r.item_ids.length > 0
          ? undoContainerPut(r.container.id, r.container.name, r.item_ids)
          : undoCommit(r.commit);
      changed(r.done ?? r.summary, { undo });
      onClose();
    } catch (err) {
      const parsed = err instanceof ApiError ? (err.body as { parsed?: QuickResult } | null)?.parsed : undefined;
      if (parsed) setReading(parsed);
      else fail(err, applyTyped);
    } finally {
      setBusy(false);
    }
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !item || !location) return;
    setBusy(true);
    try {
      let photo: string | undefined;
      if (file) {
        const form = new FormData();
        form.append("file", file);
        photo = (await api.post<{ sha: string }>("/api/photos", form)).sha;
      }
      const r = await api.post<{ commit: string | null }>("/api/sightings", {
        item, location, seen_at: new Date(at).toISOString(), note: note || undefined, photo,
        source: mode === "moved" ? "placed" : "manual",
      });
      const placeLabel = findPlace(places, location)?.phrase ?? "that place";
      changed(sightingDone(name || "It", placeLabel), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
      onClose();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  const title = itemName ? (mode === "moved" ? `Where is ${itemName} now?` : `Where did you see ${itemName}?`)
    : "Log where something is";
  const fresh = reading && !isStale(reading, typed) ? reading : null;
  return (
    <Dialog open={open} title={title} onClose={onClose}>
      <form className="form" onSubmit={save}>
        {!itemId && <div className="snap-new"><PhotoPick cameraOnly="Photograph something new" label="" onPick={(f) => { onClose(); openAddItem({ photo: f[0] }); }} /></div>}
        {!itemId && (
          <div className="field typed-line">
            <label htmlFor="log-typed">Or type it <em>Enter saves it</em></label>
            <input id="log-typed" className="input" value={typed} autoComplete="off" spellCheck={false} enterKeyHint="done"
              placeholder="glasses on the sofa" aria-describedby="log-typed-reads" data-autofocus={text ? "" : undefined}
              onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") { e.preventDefault(); void applyTyped(); }
                if (e.key === "Escape" && typed) { e.preventDefault(); e.stopPropagation(); setTyped(""); }
              }} />
            <p id="log-typed-reads" className={reading && !fresh ? "field-hint stale" : "field-hint"} aria-live="polite">
              {!reading ? "Type a thing and a place, or pick them below."
                : reading.intent !== "seen" ? "This line logs where things are: say a thing and a place, e.g. “glasses on the sofa”."
                : reading.ready ? (
                    <>
                      Reads as: <b>{reading.summary}</b>
                      {reading.container && <> <Chip tone="pin">→ inside {reading.container.name}</Chip></>}
                    </>
                  )
                : (
                    <>
                      {reading.container && <><Chip tone="pin">→ inside {reading.container.name}</Chip>{" "}</>}
                      {reading.problems.join(" ")}
                    </>
                  )}
            </p>
          </div>
        )}
        {!itemId && (
          <div className="field">
            <label htmlFor="log-item">What</label>
            <ItemPicker id="log-item" value={item} onChange={(id, n) => { setItem(id); setName(n); }} required autoFocus={!text} />
          </div>
        )}
        <div className="field">
          <label htmlFor="log-place">Where</label>
          <PlacePicker id="log-place" value={location} onChange={setLocation} itemId={item || undefined} here={near}
            moving={mode === "moved"} chips required autoFocus={!!itemId} />
        </div>
        <div className="field-row">
          <label className="field">
            <span>When</span>
            <input className="input" type="datetime-local" value={at} max={localNow()} onChange={(e) => setAt(e.target.value)} />
          </label>
          <div className="field">
            <span>Photo <em className="muted">(optional, location data removed)</em></span>
            <PhotoField file={file} onFile={setFile} />
          </div>
        </div>
        <label className="field">
          <span>Note <em className="muted">(optional)</em></span>
          <input className="input" value={note} maxLength={200} placeholder="e.g. behind the monitor"
            onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!item || !location}
            hint={!item ? "Pick a thing and a place" : "Pick a place"}>
            {mode === "moved" ? "Save where it is" : "Save sighting"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export function CheckDialog({ open, onClose, itemId, itemName, candidates }: {
  open: boolean; onClose: () => void; itemId: string; itemName: string;
  candidates: { location: string; phrase: string }[];
}) {
  const { places, changed, fail } = useApp();
  const [other, setOther] = useState("");
  const gate = useGate();
  useEffect(() => { if (open) setOther(""); }, [open]);

  function check(location: string) {
    // One check per tap, and no other choice while it saves: a double tap makes one change (spec 028).
    void gate.run("check", async () => {
      try {
        const r = await api.post<{ commit: string | null }>("/api/checks", { item: itemId, location });
        const place = findPlace(places, location);
        changed(checkDone(itemName, place ? { kind: place.kind, name: place.name, phrase: place.phrase } : null),
          { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
        onClose();
      } catch (err) {
        fail(err, () => check(location));
      }
    });
  }
  const saving = gate.busy("check");

  return (
    <Dialog open={open} title={`Where did you look for ${itemName}?`} onClose={onClose}
      lead="lastseen lowers the chance of each place you rule out and re-ranks the rest.">
      <div className="choice-list">
        {candidates.filter((c) => c.location !== "elsewhere").map((c) => (
          <button key={c.location} type="button" className="choice" disabled={saving} aria-busy={saving || undefined}
            onClick={() => check(c.location)}>
            {c.phrase}
          </button>
        ))}
      </div>
      <div className="field-row end">
        <div className="field">
          <label htmlFor="check-other">Somewhere else</label>
          <PlacePicker id="check-other" value={other} onChange={setOther} placeholder="Type a place" />
        </div>
        <Button disabled={!other} busy={saving} onClick={() => check(other)}>Not there</Button>
      </div>
    </Dialog>
  );
}

const CURRENCIES = ["EUR", "INR", "USD", "GBP"];
const CURRENCY_KEY = "lastseen.currency";

/** The currency of the last price you typed (a per-viewer convenience; EUR without it). */
function lastCurrency(): string {
  try {
    const c = localStorage.getItem(CURRENCY_KEY);
    return c && CURRENCIES.includes(c) ? c : "EUR";
  } catch {
    return "EUR";
  }
}

function rememberCurrency(c: string) {
  try { localStorage.setItem(CURRENCY_KEY, c); } catch { /* private window: EUR next time */ }
}

export function AddItemDialog({ open, onClose, init }: { open: boolean; onClose: () => void; init: AddItemInit }) {
  const { categories, places, changed, fail, navigate } = useApp();
  const [name, setName] = useState("");
  const [brand, setBrand] = useState("");
  const [model, setModel] = useState("");
  const [category, setCategory] = useState("");
  const [choosing, setChoosing] = useState(false);
  const [location, setLocation] = useState("");
  const [aliases, setAliases] = useState("");
  const [critical, setCritical] = useState(false);
  const [isContainer, setIsContainer] = useState(false);
  const [price, setPrice] = useState("");
  const [currency, setCurrency] = useState("EUR");
  const [size, setSize] = useState("");
  const [product, setProduct] = useState({ code: "", link: "" });
  const [problem, setProblem] = useState("");
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [busy, setBusy] = useState<"" | "save" | "another">("");
  const [photo, setPhoto] = useState<File | null>(null);
  const nameRef = useRef<HTMLInputElement>(null);

  function clearThing() {
    setBrand(""); setModel(""); setCategory(""); setChoosing(false); setAliases(""); setCritical(false); setIsContainer(false); setPrice(""); setSize(""); setPhoto(null); setProduct({ code: "", link: "" }); setProblem("");
    setSuggestions([]);
  }

  useEffect(() => {
    if (open) {
      clearThing();
      setName(init.name ?? "");
      setLocation(init.location ?? "");
      setPhoto(init.photo ?? null);
      setCurrency(lastCurrency());
    }
  }, [open, init]);

  useEffect(() => {
    if (!name.trim()) { setSuggestions([]); return; }
    const t = setTimeout(() => {
      api.post<Suggestion[]>("/api/categories/suggest", { name, brand }).then(setSuggestions).catch(() => setSuggestions([]));
    }, 200);
    return () => clearTimeout(t);
  }, [name, brand]);

  const cats = useMemo(() => flatCategories(categories), [categories]);
  const top = suggestions[0];
  // The server files it under its best guess when that's at least 0.5 (else Other): show that guess, or ask.
  const guess = top && top.category !== "other" && top.score >= 0.5 ? top : undefined;
  const chosen = category ? cats.find((c) => c.id === category) : undefined;

  const isGarment = category ? isClothing(categories, category) : guess?.path[0] === "Clothing";

  async function save(another: boolean) {
    if (busy || !name.trim()) return;
    const which = typed(product.code, product.link);
    if ("problem" in which) return setProblem(which.problem);
    setProblem("");
    setBusy(another ? "another" : "save");
    try {
      if (price) rememberCurrency(currency);
      // a garment's photo is cut out for the closet, anything else is kept as it is (spec 053)
      let shot: { photo?: string; picture?: string } = {};
      if (photo) {
        const form = new FormData();
        form.append("file", photo);
        if (isGarment) {
          const d = await api.post<Digitised>("/api/closet/digitise", form);
          shot = { photo: d.photo ?? undefined, picture: d.picture ?? undefined };
        } else shot = { photo: (await api.post<{ sha: string }>("/api/photos", form)).sha };
      }
      const created = await api.post<Item & { commit: string | null }>("/api/items", {
        name, brand: brand || undefined, model: model || undefined, category: category || undefined,
        aliases: aliases.split(",").map((a) => a.trim()).filter(Boolean),
        importance: critical ? "critical" : "normal",
        is_container: isContainer || undefined,
        purchase: price ? { price: Number(price), currency } : undefined,
        photo: shot.photo, product: which.product,
        wardrobe: size || shot.picture ? { size: size || undefined, picture: shot.picture } : undefined,
        location: location || undefined,
      });
      const phrase = created.location?.phrase ?? (location ? findPlace(places, location)?.phrase : undefined);
      changed(addedDone(created.name, created.category_path, phrase), {
        scopes: ["items", "categories"],
        undo: { run: () => api.del(`/api/items/${encodeURIComponent(created.id)}`), done: archivedDone(created.name), scopes: ["items", "categories"] },
      });
      if (another) {
        clearThing();
        setName("");
        nameRef.current?.focus();
      } else {
        onClose();
        if (!location) navigate(`#/item/${created.id}`);       // not placed yet: its page has "Log where it is…"
      }
    } catch (err) {
      fail(err);
    } finally {
      setBusy("");
    }
  }

  return (
    <Dialog open={open} title="Add an item to track" onClose={onClose}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); void save(false); }}>
        <div className="field">
          <span>Photo <em className="muted">(optional, location data removed)</em></span>
          <PhotoField file={photo} onFile={setPhoto} />
        </div>
        <div className="field">
          <label htmlFor="add-name">Name</label>
          <input id="add-name" ref={nameRef} className="input" data-autofocus required maxLength={80} value={name}
            placeholder="e.g. Blue umbrella" aria-describedby="add-category-line" onChange={(e) => setName(e.target.value)} />
          <p id="add-category-line" className="field-hint category-line" aria-live="polite">
            {chosen ? <>Category: <b>{chosen.label}</b></>
              : guess ? <>Category: <b>{guess.path.join(" › ")}</b> · suggested</>
              : name.trim() ? "Pick a category, or leave it for Organise." : null}
            {(chosen || guess) && !choosing && <> · <button type="button" className="link-btn" onClick={() => setChoosing(true)}>Change</button></>}
          </p>
        </div>
        {(choosing || (!guess && !chosen && name.trim())) && (
          <div className="field">
            <label htmlFor="add-category">Category</label>
            <CategorySelect id="add-category" categories={categories} value={category} onChange={setCategory}
              emptyLabel={guess ? `Use the suggestion (${guess.path.join(" › ")})` : "Pick a category"} />
            {!category && suggestions.filter((x) => x.category !== "other" && x.score > 0).length > 0 && (
              <div className="chips" role="group" aria-label="Likely categories">
                {suggestions.filter((x) => x.category !== "other" && x.score > 0).slice(0, 3).map((x) => (
                  <Chip key={x.category} onClick={() => setCategory(x.category)} title={x.reason}>{x.path.join(" › ")}</Chip>
                ))}
              </div>
            )}
          </div>
        )}
        <div className="field">
          <label htmlFor="add-place">Where is it now? <em>(optional)</em></label>
          <PlacePicker id="add-place" value={location} onChange={setLocation} chips placeholder="Type a place, or leave it for later" />
        </div>
        <div className="field-row">
          <label className="field"><span>Brand</span>
            <input className="input" value={brand} onChange={(e) => setBrand(e.target.value)} /></label>
          <label className="field"><span>Model</span>
            <input className="input" value={model} onChange={(e) => setModel(e.target.value)} /></label>
        </div>
        <ProductFields make={false} value={{ brand, model, ...product }} onChange={({ code, link }) => { setProduct({ code, link }); setProblem(""); }} />
        <label className="field">
          <span>Other names <em className="muted">(comma separated, helps search)</em></span>
          <input className="input" value={aliases} placeholder="wristwatch, gold watch" onChange={(e) => setAliases(e.target.value)} />
        </label>
        <div className="field-row">
          <div className="field">
            <label htmlFor="add-price">Price paid <em className="muted">(optional, for cost per use)</em></label>
            <div className="price-row">
              <input id="add-price" className="input" type="number" inputMode="decimal" min={0} step="0.01" value={price}
                onChange={(e) => setPrice(e.target.value)} />
              <select className="select" value={currency} aria-label="Currency" onChange={(e) => setCurrency(e.target.value)}>
                {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
          </div>
          {isGarment && <label className="field"><span>Size</span>
            <input className="input" value={size} placeholder="M, 32/32, 43" onChange={(e) => setSize(e.target.value)} /></label>}
        </div>
        <label className="check">
          <input type="checkbox" checked={critical} onChange={(e) => setCritical(e.target.checked)} />
          Critical: flag it when it hasn't been seen for a while (passport, keys)
        </label>
        <label className="check">
          <input type="checkbox" checked={isContainer} onChange={(e) => setIsContainer(e.target.checked)} />
          Container: holds other items (box, toolbox, pouch — moving it moves its contents)
        </label>
        {problem && <p className="error small" role="alert">{problem}</p>}
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button busy={busy === "another"} disabled={!name.trim() || busy === "save"} onClick={() => void save(true)}>Save &amp; add another</Button>
          <Button type="submit" variant="primary" busy={busy === "save"} disabled={!name.trim() || busy === "another"} hint="Give it a name">Add item</Button>
        </div>
      </form>
    </Dialog>
  );
}

function isClothing(tree: Category[], id: string): boolean {
  const find = (nodes: Category[]): Category | undefined =>
    nodes.map((n) => (n.id === id ? n : find(n.children))).find(Boolean);
  return find(tree)?.path[0] === "Clothing";
}
