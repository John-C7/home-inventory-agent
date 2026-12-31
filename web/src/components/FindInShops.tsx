import { useId, useState } from "react";
import { api, ApiError, errorText } from "../api";
import { useApp } from "../app-context";
import { shopOf } from "../lib/product";
import { copyToClipboard } from "../lib/settings";
import type { Product, ProductFind } from "../types";
import { Button, Pill } from "./ui";

interface Row { find: ProductFind; keep: boolean }

/** Your own AI app looks for the products (spec 067): its words to copy, its answer to paste, and what it found to say yes to. */
export function FindInShops({ items, details, sheet = false }: { items: string[]; details: boolean; sheet?: boolean }) {
  const { changed, fail } = useApp(), id = useId();
  const [words, setWords] = useState<{ for: string; text: string } | null>(null), [copied, setCopied] = useState("");
  const [text, setText] = useState(""), [rows, setRows] = useState<Row[]>([]), [said, setSaid] = useState(""), [problem, setProblem] = useState("");
  const [busy, setBusy] = useState<"" | "words" | "read" | "keep">("");
  const key = `${items.join()} ${details}`, now = words?.for === key ? words.text : null;

  async function copy() {
    setProblem(""); setCopied("");
    setBusy("words");
    try {
      const got = now ?? (await api.post<{ words: string }>("/api/products/words", { items, details, sheet })).words;
      setWords({ for: key, text: got });
      await copyToClipboard(got, "Copying was refused. Select the words below and copy them.");
      setCopied(key);
    } catch (e) { setProblem(e instanceof ApiError ? e.detail : e instanceof Error && e.name === "NotAllowedError" ? "Copying was refused. Select the words below and copy them." : errorText(e)); }
    finally { setBusy(""); }
  }
  async function read() {
    setProblem(""); setSaid("");
    setBusy("read");
    try {
      const got = await api.post<{ found: ProductFind[]; missing: string[]; refused: number }>("/api/products/read", { items, text });
      const fresh = got.found.filter((f) => !f.have);
      setRows(fresh.map((find) => ({ find, keep: false })));
      setSaid([got.missing.length && `Nothing good found for ${got.missing.join(", ")}.`, got.found.length > fresh.length && "The links you already have are left out.",
        got.refused && `${got.refused} ${got.refused === 1 ? "line" : "lines"} couldn't be used.`].filter(Boolean).join(" "));
      if (fresh.length) setText("");
    } catch (e) { setProblem(e instanceof ApiError ? e.detail : errorText(e)); } finally { setBusy(""); }
  }
  const keep = rows.filter((r) => r.keep);
  async function accept() {
    setBusy("keep");
    try {
      const { before } = await api.post<{ before: { item: string; brand: string; model: string; product: Product | null }[] }>("/api/products/accept", {
        rows: keep.map(({ find: f }) => ({ item: f.item, ...f.link, similar: f.similar, brand: f.brand, model: f.model, code: f.code })) });
      changed(before.length === 1 ? `Linked ${keep[0].find.name} to its product` : `Linked ${before.length} things to their products`, { scopes: ["items"], undo: {
        run: async () => { for (const { item, ...was } of before) await api.patch(`/api/items/${encodeURIComponent(item)}`, was); }, done: "The product details are as they were.", scopes: ["items"] } });
      setRows((rs) => rs.filter((r) => !r.keep));
    } catch (e) { fail(e, accept); } finally { setBusy(""); }
  }

  return (
    <div className="find-shops">
      <ol className="small">
        <li>Copy the words, and paste them {items.length === 1 ? "with its photo" : "in the chat that has the photos"}.</li>
        <li>Copy the whole answer, and paste it here.</li>
      </ol>
      <div className="row"><Button busy={busy === "words"} onClick={() => void copy()}>{copied === key ? "Copied" : "Copy the search words"}</Button></div>
      {now && <details><summary>See the words</summary><pre className="studio-words">{now}</pre></details>}
      <label className="field" htmlFor={id}><span>The answer</span>
        <textarea id={id} className="input studio-code" rows={3} spellCheck={false} placeholder={'{"id": "ls…'} value={text} onChange={(e) => setText(e.target.value)} /></label>
      <div className="row"><Button busy={busy === "read"} disabled={!text.trim()} hint="Paste the answer first" onClick={() => void read()}>Read the answer</Button></div>
      {problem && <p className="error small" role="alert">{problem}</p>}
      {said && <p className="small" role="status">{said}</p>}
      {rows.length > 0 && (
        <>
          <p className="small">Open each page and look before you keep it. AI apps sometimes make addresses up.</p>
          <ul className="find-rows">{rows.map(({ find: f, keep: on }, n) => {
            const fills = [f.brand && `brand ${f.brand}`, f.model && `model ${f.model}`, f.code && `code ${f.code}`].filter(Boolean).join(", ");
            return (
              <li key={`${f.item} ${f.link.url}`}>
                <label className="check"><input type="checkbox" checked={on} aria-label={`Keep ${shopOf(f.link.url)} for ${f.name}`}
                  onChange={(e) => setRows((rs) => rs.map((r, i) => (i === n ? { ...r, keep: e.target.checked } : r)))} />
                  <span><b>{f.name}</b> {f.similar && <Pill tone="warn">similar</Pill>}<br />{f.link.title ?? shopOf(f.link.url)}
                    <span className="muted small"> · {shopOf(f.link.url)}{fills && `. Fills in ${fills}`}</span></span></label>
                <a className="btn btn-small" href={f.link.url} target="_blank" rel="noopener noreferrer" aria-label={`Open ${shopOf(f.link.url)} for ${f.name}`}>Open</a>
              </li>);
          })}</ul>
          <div className="form-actions"><Button variant="primary" busy={busy === "keep"} disabled={!keep.length} hint="Tick the ones that are right" onClick={() => void accept()}>
            {keep.length > 1 ? `Keep ${keep.length} links` : "Keep the link"}</Button></div>
        </>)}
    </div>
  );
}
