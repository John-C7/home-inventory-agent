import { api } from "../api";
import { useApp } from "../app-context";
import { useGate } from "../lib/undo";
import type { ItemDetail } from "../types";
import { Button } from "./ui";

type Version = NonNullable<ItemDetail["versions"]>[number];
const WORD: Record<Version["kind"], string> = { photo: "Your photo", cutout: "Cut out", improved: "Improved", drawn: "Drawing" };

/** Every picture of a thing (specs 062, 066): press one and it shows everywhere. The photo and first cut-out always stay. */
export function PictureVersions({ item }: { item: ItemDetail }) {
  const { changed, fail } = useApp();
  const gate = useGate();
  const list = item.versions ?? [];
  const shown = list.find((v) => v.shown);
  const path = (v: Version) => `/api/items/${encodeURIComponent(item.id)}/pictures/${v.sha}`;
  const show = (v: Version) => void gate.run("versions", async () => {
    try {
      await api.post(`${path(v)}/show`);
      changed(`${item.name} shows ${WORD[v.kind].toLowerCase()} now`, { scopes: ["items"],
        undo: shown && { run: () => api.post(`${path(shown)}/show`), done: "Changed back.", scopes: ["items"] } });
    } catch (e) { fail(e); }
  });
  const remove = (v: Version) => void gate.run("versions", async () => {
    try {
      await api.del(path(v));
      changed(`Removed a picture of ${item.name}`, { scopes: ["items"] });
    } catch (e) { fail(e); }
  });
  return (
    <ul className="versions" aria-label="Which picture shows">{list.map((v) => (
      <li key={v.sha}>
        <button type="button" className="plate-pic" aria-pressed={v.shown} disabled={gate.busy("versions")} aria-label={`Show ${WORD[v.kind].toLowerCase()}`} onClick={() => { if (!v.shown) show(v); }}>
          <img className={v.kind === "photo" ? "gp gp-photo" : "gp"} src={`/api/photos/${v.sha}`} alt="" width={96} height={96} loading="lazy" decoding="async" /></button>
        <span className="small">{WORD[v.kind]}</span>
        {v.full && <a className="small" href={`/api/photos/${v.full}`} target="_blank" rel="noreferrer">Full size</a>}
        {(v.kind === "improved" || v.kind === "drawn") && !v.shown && <Button size="sm" variant="ghost" onClick={() => remove(v)}>Remove</Button>}
      </li>))}</ul>
  );
}
