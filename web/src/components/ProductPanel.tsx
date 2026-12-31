import { useRef, useState } from "react";
import { api } from "../api";
import { useApp } from "../app-context";
import { cleanUrl, linkOf, MAX_LINKS, searchUrl, shareText, shopOf, withLink } from "../lib/product";
import { copyToClipboard } from "../lib/settings";
import type { Item, Product, StudioPack } from "../types";
import { FindInShops } from "./FindInShops";
import { ScanCode } from "./ProductFields";
import { Button, Dialog, Pill } from "./ui";

/** Which product a thing is: buy it again, send it to a friend, and the links and code behind that (spec 067). */
export function ProductPanel({ item }: { item: Item }) {
  const { toast, fail, changed } = useApp();
  const [link, setLink] = useState(""), [problem, setProblem] = useState(""), [finding, setFinding] = useState(false);
  const p = item.product, links = p?.links ?? [], buy = linkOf(p);
  // One after another, each on what lastseen holds at that moment: leaving the code field and pressing Add are two at once, and what's on
  // the page may be a moment old. So no button is switched off meanwhile: that would lose the press that left the field.
  const line = useRef<Promise<unknown>>(Promise.resolve()), at = `/api/items/${encodeURIComponent(item.id)}`;
  function inLine<T>(step: () => Promise<T>): Promise<T> {
    const done = line.current.then(step);
    line.current = done.catch(() => undefined);
    return done;
  }
  async function save(change: (now: Product | null) => Product | null, message: string): Promise<boolean> {
    try {
      await inLine(async () => {
        const was = (await api.get<Item>(at)).product ?? null, next = change(was);
        await api.patch(at, { product: next?.code || next?.links?.length ? next : null });
        changed(message, { scopes: ["items"], undo: { run: () => inLine(() => api.patch(at, { product: was })), done: `Put ${item.name} back as it was.`, scopes: ["items"] } });
      });
      return true;
    } catch (e) { fail(e, () => save(change, message)); return false; }
  }

  async function add(text = link) {
    const url = cleanUrl(text), room = url && withLink(p, { url });
    if (!url) return setProblem("That isn't a web address. It looks like https://shop.com/the-thing.");
    if (!room) return setProblem(`A thing holds up to ${MAX_LINKS} links. Remove one first.`);
    setProblem("");
    if (await save((now) => withLink(now, { url }) ?? now, `Linked ${item.name} to ${shopOf(url)}`)) setLink("");
  }
  async function setCode(code: string) {
    if (code.trim() !== (p?.code ?? "")) await save((now) => ({ ...now, code: code.trim() || null }), `Saved the product code of ${item.name}`);
  }
  async function share() {
    const text = shareText(item);
    try {
      if (navigator.share) return await navigator.share({ title: item.name, text });
      await copyToClipboard(text);
      toast("Copied. Paste it in a message.");
    } catch (e) { if ((e as Error).name !== "AbortError") fail(e, share); }
  }

  return (
    <section className="panel product-panel" aria-labelledby="product-title">
      <h2 className="panel-title" id="product-title">The product</h2>
      <div className="row">
        {buy && <a className="btn btn-primary" href={buy} target="_blank" rel="noopener noreferrer">Buy again</a>}
        <Button onClick={() => void share()}>Share</Button>
        {!item.archived && <Button onClick={() => setFinding(true)}>Find it in shops…</Button>}
      </div>
      {links.length > 0 && (
        <ul className="product-links">{links.map((l) => (
          <li key={l.url}>
            <span><a href={cleanUrl(l.url) ?? undefined} target="_blank" rel="noopener noreferrer">{l.title ?? shopOf(l.url)}</a>{l.title && <span className="muted small"> {shopOf(l.url)}</span>} {l.similar && <Pill tone="warn">similar</Pill>}</span>
            {!item.archived && <span className="row">
              <Button size="sm" variant="ghost" aria-label={l.similar ? `${shopOf(l.url)} has the very same one` : `${shopOf(l.url)} has only a similar one`}
                onClick={() => void save((now) => withLink(now, { ...l, similar: !l.similar }), l.similar ? "Marked as the same product" : "Marked as similar")}>{l.similar ? "It's the same" : "Only similar"}</Button>
              <Button size="sm" variant="ghost" aria-label={`Remove the link to ${shopOf(l.url)}`} onClick={() => void save((now) => ({ ...now, links: now?.links?.filter((x) => x.url !== l.url) }), `Removed the link to ${shopOf(l.url)}`)}>Remove</Button>
            </span>}
          </li>))}</ul>)}
      {!item.archived && (
        <div className="field-row">
          <form className="field" onSubmit={(e) => { e.preventDefault(); void add(); }}>
            <label htmlFor="product-link">Shop link</label>
            <span className="product-add"><input id="product-link" className="input" inputMode="url" maxLength={2000} placeholder="https://…" autoCapitalize="none" spellCheck={false}
              value={link} onChange={(e) => { setLink(e.target.value); setProblem(""); }} aria-describedby={problem ? "product-problem" : undefined} />
              <Button type="submit" disabled={!link.trim()}>Add</Button></span>
            {problem && <p id="product-problem" className="error small" role="alert">{problem}</p>}
          </form>
          <div className="field">
            <label htmlFor="product-code">Product code</label>
            <input id="product-code" className="input" maxLength={40} placeholder="On the label or barcode" spellCheck={false} defaultValue={p?.code ?? ""} key={`pc-${item.version.commit}`}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); e.currentTarget.blur(); } }} onBlur={(e) => void setCode(e.target.value)} />
            <ScanCode onRead={(f) => void ("url" in f ? add(f.url) : setCode(f.code))} />
          </div>
        </div>)}
      {finding && <FindDialog item={item} onClose={() => setFinding(false)} />}
    </section>
  );
}

function FindDialog({ item, onClose }: { item: Item; onClose: () => void }) {
  const { fail } = useApp();
  const known = !!(item.brand || item.model || item.product?.code || item.wardrobe?.material);
  const [details, setDetails] = useState(false), [busy, setBusy] = useState(false), [whole, setWhole] = useState(false);
  /** The photo as a pack for an AI app has it: without its data, and without the room behind it when it was cut out. */
  async function save() {
    setBusy(true);
    try {
      const pack = await api.post<StudioPack>("/api/studio/packs", { items: [item.id] });
      setWhole(pack.items[0].whole);
      const a = document.createElement("a");
      a.href = pack.files[0].url;
      a.download = pack.files[0].name;
      a.click();
    } catch (e) { fail(e, save); } finally { setBusy(false); }
  }
  return (
    <Dialog open wide title={`Find ${item.name} in shops`} onClose={onClose} lead="lastseen looks nothing up itself. Search yourself, or let your own AI app do it.">
      <div className="form">
        <div><a className="btn" href={searchUrl(item)} target="_blank" rel="noopener noreferrer">Search the web for it</a></div>
        <h3>Or ask your AI app</h3>
        <p className="small">Gemini, ChatGPT or Claude, with web search on. What you paste goes to that app, under its own privacy rules.</p>
        {(item.photo || item.cutout) && <div className="row"><Button busy={busy} onClick={() => void save()}>Save its photo</Button>
          {whole && <span className="small muted">It's the whole photo, with the room in it.</span>}</div>}
        {known && <label className="check"><input type="checkbox" checked={details} onChange={(e) => setDetails(e.target.checked)} /> Include product details
          <span className="muted small">Brand, model, material and code. Never where it is or what you paid.</span></label>}
        <FindInShops items={[item.id]} details={details} />
      </div>
    </Dialog>
  );
}
