import { useMemo, useRef, useState } from "react";
import { api, ApiError, errorText, useApi } from "../api";
import { useApp } from "../app-context";
import { COLOURS, pooled } from "../lib/closet";
import { typed } from "../lib/product";
import { undoCommit } from "../lib/undo";
import { addLabel, collectionWords, countOf } from "../lib/catalog";
import type { Category, ClosetStatus, CollectionId, Digitised } from "../types";
import { ThingPicture } from "./ThingPicture";
import { PhotoPick } from "./PhotoPick";
import { PlacePicker } from "./PlacePicker";
import { NO_PRODUCT, type ProductDraft, ProductFields } from "./ProductFields";
import { Button, CategorySelect, Dialog, Segmented } from "./ui";

const MAX = 60;
type What = "new" | "picture" | "skip";
interface Row { key: number; file: string; state: "waiting" | "ready" | "failed"; problem?: string; d?: Digitised; name: string; category: string; color: string; product: ProductDraft; what: What }

const without = (tree: Category[], id: string): Category[] => tree.filter((c) => c.id !== id);
const only = (tree: Category[], id: string): Category[] => tree.flatMap((c) => (c.id === id ? [c] : only(c.children, id)));

/** Add from photos (spec 053): pick many, look over what lastseen made of each, save them together. */
export default function ClosetAdd({ onClose, collection = "wardrobe" }: { onClose: () => void; collection?: CollectionId }) {
  const words = collectionWords(collection), desk = collection === "desk";
  const { categories, changed, fail } = useApp();
  const status = useApi<ClosetStatus>("/api/closet/status", []);
  const [rows, setRows] = useState<Row[]>([]);
  const [place, setPlace] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const nextKey = useRef(1);
  const open = useRef(true);
  const choices = useMemo(() => (desk ? without(categories, "clothing") : only(categories, collection === "shoes" ? "footwear" : "clothing")), [categories, desk, collection]);
  const set = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const waiting = rows.filter((r) => r.state === "waiting").length;
  const fresh = rows.filter((r) => r.state === "ready" && r.what === "new");
  const pictures = rows.filter((r) => r.state === "ready" && r.what === "picture" && r.d?.same);
  const nameless = fresh.filter((r) => !r.name.trim()).length;

  async function read(list: FileList | null) {
    const files = [...(list ?? [])].slice(0, MAX - rows.length);
    if (!files.length) return;
    setError(list!.length > files.length ? `lastseen takes ${MAX} photos at a time, so the rest were left out.` : "");
    const made = files.map((f): Row => ({ key: nextKey.current++, file: f.name, state: "waiting", name: "", category: "", color: "", product: NO_PRODUCT, what: "new" }));
    setRows((rs) => [...rs, ...made]);
    // Two at a time: one is being looked at while the next one uploads.
    await pooled(files, 2, async (file, i) => {
      if (!open.current) return;
      const { key } = made[i];
      try {
        const form = new FormData();
        form.append("file", file);
        const d = await api.post<Digitised>(`/api/closet/digitise?collection=${collection}`, form);
        set(key, { state: "ready", d, name: d.suggestion.name, category: desk ? "" : d.suggestion.category, color: d.suggestion.color, what: d.same ? "skip" : "new" });
      } catch (e) {
        set(key, { state: "failed", problem: e instanceof ApiError ? e.detail : errorText(e), what: "skip" });
      }
    });
  }

  async function save() {
    if (busy) return;
    const which = fresh.map((r) => typed(r.product.code, r.product.link)), wrong = which.findIndex((w) => "problem" in w);
    if (wrong >= 0) return setError(`${fresh[wrong].name.trim()}: ${(which[wrong] as { problem: string }).problem}`);
    setBusy(true);
    setError("");
    try {
      let commit: string | null = null;
      if (fresh.length) {
        const r = await api.post<{ commit: string | null }>("/api/closet/items", {
          location: place || undefined, collection,
          items: fresh.map((r, n) => ({ ...which[n], brand: r.product.brand.trim() || undefined, model: r.product.model.trim() || undefined, name: r.name.trim(), category: r.category || undefined, color: r.color.trim(), tags: r.d!.suggestion.tags, photo: r.d!.photo, picture: r.d!.picture })),
        });
        commit = r.commit;
        setRows((rs) => rs.filter((x) => !fresh.includes(x)));      // if a picture below fails, these aren't added twice
      }
      for (const r of pictures) {
        const item = await api.get<{ wardrobe: object | null; photo: string | null }>(`/api/items/${r.d!.same!.id}`);
        await api.patch(`/api/items/${r.d!.same!.id}`, { photo: r.d!.photo ?? item.photo,
          ...(desk ? { picture: r.d!.picture } : !r.d!.picture ? {} : { wardrobe: { ...(item.wardrobe ?? {}), picture: r.d!.picture } }) });
      }
      const said = [fresh.length && (fresh.length === 1 ? `Added ${fresh[0].name.trim()}` : `Added ${countOf(fresh.length, words)}`),
        pictures.length && `${fresh.length ? "changed" : "Changed"} ${pictures.length === 1 ? `the picture of ${pictures[0].d!.same!.name}` : `${pictures.length} pictures`}`].filter(Boolean).join(" and ");
      changed(said, { scopes: ["items", "uses", "categories", "places"], undo: fresh.length ? undoCommit(commit, ["items", "uses", "categories", "places"]) : undefined });
      close();
    } catch (e) {
      if (e instanceof ApiError && e.status < 500) setError(e.detail); else fail(e, save);
    } finally {
      setBusy(false);
    }
  }
  const close = () => { open.current = false; onClose(); };
  const go = fresh.length ? addLabel(fresh.length, words) : pictures.length ? "Save the pictures" : "Add";

  return (
    <Dialog open wide title={collection === "wardrobe" ? "Add clothes from photos" : collection === "shoes" ? "Add shoes from photos" : "Add desk things from photos"} onClose={close} className="closet-add"
      lead={words.lead}>
      <div className="row">
        <PhotoPick multiple autoFocus label={rows.length ? "More photos…" : "Choose photos…"} onPick={(f) => void read(f)} />
        <span className="small muted" role="status">{waiting ? `Looking at ${waiting} ${waiting === 1 ? "photo" : "photos"}…`
          : desk ? "Cut out on this computer. Your photos stay here, and the names are yours to give." : status.data && !status.data.ready ? <>Labels are off: {status.data.why} A plain background still gets cut out.</>
            : status.data ? "Labelled on this computer. Your photos stay here." : ""}</span>
      </div>
      {rows.length > 0 && (
        <ul className="closet-rows">{rows.map((r) => (
          <li key={r.key} data-what={r.what}>
            <span className="plate-pic">{r.d ? <ThingPicture item={{ garment: !desk, name: r.name, category: r.category, color: r.color, photo: r.d.photo, picture: r.d.picture }} /> : null}</span>
            {r.state === "waiting" && <p className="muted small">{r.file}</p>}
            {r.state === "failed" && <p className="error small">{r.file}: {r.problem}</p>}
            {r.state === "ready" && r.d && (
              <div className="closet-row">
                {r.d.same && (
                  <div className="closet-same">
                    <p className="small">Already here as <a href={`#/item/${r.d.same.id}`} onClick={close}>{r.d.same.name}</a> <span className="plate-tag">{r.d.same.tag}</span> ({r.d.same.why})</p>
                    <Segmented label={`What to do with ${r.file}`} value={r.what} onChange={(what) => set(r.key, { what })}
                      options={[{ id: "skip", label: "Skip" }, { id: "picture", label: "Use this picture" }, { id: "new", label: "It's another one" }]} />
                  </div>
                )}
                {r.what === "new" && (
                  <div className="closet-fields">
                    <input className="input" aria-label={`Name of ${r.file}`} placeholder={words.example} maxLength={80} value={r.name} onChange={(e) => set(r.key, { name: e.target.value })} />
                    <CategorySelect categories={choices} emptyLabel={desk ? "Kind: from its name" : undefined} label={`Category of ${r.name || r.file}`} value={r.category} onChange={(category) => set(r.key, { category })} />
                    <input className="input" aria-label={`Colour of ${r.name || r.file}`} placeholder="Colour" list="closet-colours" maxLength={40} value={r.color} onChange={(e) => set(r.key, { color: e.target.value })} />
                  </div>
                )}
                {r.what === "new" && (
                  <details><summary>Product details <span className="sr-only">of {r.name || r.file} </span><span className="muted">(optional)</span></summary>
                    <ProductFields of={r.name || r.file} value={r.product} onChange={(product) => set(r.key, { product })} /></details>
                )}
                {r.what === "new" && hint(r, desk) && <p className="muted small">{hint(r, desk)}</p>}
              </div>
            )}
            <Button size="sm" variant="ghost" onClick={() => setRows((rs) => rs.filter((x) => x.key !== r.key))} title={`Leave out ${r.name || r.file}`}>Remove</Button>
          </li>))}
        </ul>
      )}
      <datalist id="closet-colours">{Object.keys(COLOURS).map((c) => <option key={c} value={c} />)}</datalist>
      {rows.length > 0 && (
        <>
          <div className="field">
            <label htmlFor="closet-place">Where do they live? <span className="muted">(optional)</span></label>
            <PlacePicker id="closet-place" value={place} onChange={setPlace} placeholder="Type a place: wardrobe, rack, drawer…" />
          </div>
          {error && <p className="error small" role="alert">{error}</p>}
          <div className="form-actions">
            <Button variant="ghost" onClick={close}>Cancel</Button>
            <Button variant="primary" busy={busy} disabled={!!waiting || !!nameless || fresh.length + pictures.length === 0}
              hint={waiting ? "Still looking at the photos" : nameless ? `Name every ${words.one} first` : "Nothing to add yet"} onClick={() => void save()}>{go}</Button>
          </div>
        </>
      )}
    </Dialog>
  );
}

function hint(r: Row, desk: boolean): string {
  const d = r.d!;
  if (!d.garment && !desk) return "This may not be a garment. Check the name, or leave it out.";
  if (!d.picture) return "The background was too busy to cut out, so the photo is used as it is.";
  if (d.ai && !desk && !d.suggestion.sure) return "Not sure about this one: check the name and category.";
  return "";
}
