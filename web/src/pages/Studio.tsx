import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, APP_HEADER, errorText, useApi } from "../api";
import { useApp } from "../app-context";
import { ThingPicture } from "../components/ThingPicture";
import { FindInShops } from "../components/FindInShops";
import { PhotoPick } from "../components/PhotoPick";
import { Button, Chip, ConfirmDialog, Count, EmptyState, ErrorState, Segmented, Skeleton } from "../components/ui";
import { pooled } from "../lib/closet";
import { setParam, useTitle } from "../lib/route";
import { isCode, rasterise } from "../lib/drawing";
import { askAgain, assign, chunks, redrawAgain, remarks, type StudioFailure, type StudioResult } from "../lib/studio";
import type { StudioApp, StudioHome, StudioPack, StudioThing } from "../types";

type Style = "single" | "sheet";
type Size = "1" | "2" | "4" | "10";
interface Row { key: number; r: StudioResult; id: string | null; sure: boolean; use: boolean }

/** Shop-style pictures (spec 066): choose, take a pack to your own AI app, bring its pictures back, look, keep. */
export function StudioPage({ params }: { params: URLSearchParams }) {
  useTitle("Shop-style pictures");
  const home = useApi<StudioHome>("/api/studio", ["items"]);
  const [chosen, setChosen] = useState<string[]>(() => params.getAll("item"));
  const [app, setApp] = useState<StudioApp>("photos");
  const [style, setStyle] = useState<Style>("single");
  const [size, setSize] = useState<Size>("4");
  const [whole, setWhole] = useState(false);
  const [details, setDetails] = useState(false);
  const [all, setAll] = useState(false);
  const [packs, setPacks] = useState<StudioPack[]>([]);
  const [at, setAt] = useState(0);
  const [busy, setBusy] = useState(false);
  const { fail } = useApp();
  // The packs are found again by the address, because a phone may close this page while you're in the other app.
  const [run] = useState(() => params.get("run"));
  const again = useApi<{ packs: StudioPack[] }>(run ? `/api/studio/packs?run=${encodeURIComponent(run)}` : null, []);
  useEffect(() => { if (again.data?.packs.length) setPacks((p) => (p.length ? p : again.data!.packs)); }, [again.data]);
  const waiting = useRef(new Map<string, number>());
  const [leaving, setLeaving] = useState(false);
  const things = home.data?.things;
  const shown = useMemo(() => (things ?? []).filter((t) => all || !t.improved || chosen.includes(t.id)), [things, all, chosen]);
  if (!things || (run && !again.data && !again.error)) {
    return (
      <div className="page"><header className="page-head"><h1>Shop-style pictures</h1></header>
        {home.error ? <ErrorState error={home.error} onRetry={home.reload} /> : <Skeleton variant="page" label="Loading your things" />}</div>
    );
  }
  const here = chosen.filter((id) => things.some((t) => t.id === id));
  const claude = app === "claude", sheet = !claude && style === "sheet";
  const sizes: Size[] = claude ? ["1", "2", "4"] : ["1", "4", "10"];
  const per = sheet ? 4 : Number(sizes.includes(size) ? size : "4");
  const parts = chunks(here, per);
  const known = things.filter((t) => t.about && here.includes(t.id)).length;
  const done = things.filter((t) => t.improved).length;

  async function make() {
    setBusy(true);
    try {
      const made: StudioPack[] = [], id = Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");
      for (const items of parts) made.push(await api.post<StudioPack>("/api/studio/packs", { items, app, together: sheet, whole, details, run: id }));
      setPacks(made);
      setParam("run", id);
      setAt(0);
      window.scrollTo(0, 0);
    } catch (e) { fail(e, make); } finally { setBusy(false); }
  }

  const leave = () => { setPacks([]); setChosen([]); setLeaving(false); waiting.current.clear(); setParam("run", null); };
  if (packs.length) {
    return (
      <div className="page studio">
        <header className="page-head"><h1>Shop-style pictures</h1>
          <Button variant="ghost" onClick={() => ([...waiting.current.values()].some(Boolean) ? setLeaving(true) : leave())}>Choose other things</Button></header>
        <ConfirmDialog open={leaving} onClose={() => setLeaving(false)} title="Leave these packs?" confirmLabel="Leave them"
          body="Some pictures you brought back aren't kept yet. You'd have to bring them back again." onConfirm={leave} />
        {packs.length > 1 && (
          <div className="closet-filter" role="group" aria-label="Pack">{packs.map((p, i) => (
            <Chip key={p.id} pressed={i === at} onClick={() => setAt(i)}>Pack {i + 1} <Count n={p.items.length} /></Chip>))}</div>)}
        {packs.map((p, i) => <div key={p.id} hidden={i !== at}><Pack pack={p} things={things} open={i === at} onWaiting={(n) => waiting.current.set(p.id, n)} /></div>)}
      </div>
    );
  }

  return (
    <div className="page studio">
      <header className="page-head">
        <div className="closet-title"><h1>Shop-style pictures</h1>
          <p className="muted">Take photos to Gemini, ChatGPT or Claude, and bring them back clean and ironed. Your originals stay.</p></div>
      </header>
      {things.length === 0 ? (
        <EmptyState icon="shirt" title="No photos to improve yet" actions={<a className="btn btn-primary" href="#/catalog">Go to the catalog</a>}>
          <p>Add things from photos first.</p></EmptyState>
      ) : (
        <>
          <div className="closet-filter">
            <strong>{here.length ? `${here.length} chosen` : "Choose what to improve"}</strong>
            <Button size="sm" onClick={() => setChosen(shown.map((t) => t.id))}>Choose all <Count n={shown.length} /></Button>
            {here.length > 0 && <Button size="sm" variant="ghost" onClick={() => setChosen([])}>Clear</Button>}
            {done > 0 && <Chip pressed={all} onClick={() => setAll(!all)}>Show improved ones too <Count n={done} /></Chip>}
          </div>
          {shown.length === 0 && <EmptyState inline icon="check" title="Every picture is improved." />}
          <ul className="closet-shelf">{shown.map((t) => (
            <li key={t.id} className={here.includes(t.id) ? "plate picked" : "plate"}>
              <label className="plate-pic"><ThingPicture item={t} />
                <input type="checkbox" checked={here.includes(t.id)} aria-label={`Improve ${t.name}`}
                  onChange={(e) => setChosen((c) => (e.target.checked ? [...c, t.id] : c.filter((x) => x !== t.id)))} /></label>
              <span className="plate-name">{t.name}</span>
            </li>))}</ul>
          <section className="panel studio-how" aria-label="How to send them">
            <div className="field"><span className="label">Your app</span>
              <Segmented label="Your app" value={app} onChange={setApp} options={[{ id: "photos", label: "Gemini or ChatGPT" }, { id: "claude", label: "Claude" }]} />
              <p className="muted small">{claude ? "Draws each thing in code, as a clean product drawing. It isn't a photo, and busy prints come out simpler." : "Makes a new photo of each thing. The most lifelike."}</p></div>
            {!claude && <div className="field"><span className="label">Pictures</span>
              <Segmented label="Pictures" value={style} onChange={setStyle} options={[{ id: "single", label: "One each" }, { id: "sheet", label: "Four on a sheet" }]} />
              <p className="muted small">{style === "single" ? "The best detail. Start here for prints and logos." : "The fewest steps: one picture out, one back. Fine for plain clothes."}</p></div>}
            {!sheet && (
              <div className="field"><span className="label">Photos in one message</span>
                <Segmented label="Photos in one message" value={sizes.includes(size) ? size : "4"} onChange={setSize} options={sizes.map((id) => ({ id, label: id }))} />
                <p className="muted small">{claude ? "Fewer in a message leaves more care for each. Choose 1 for a print you love." : "Gemini makes up to 4 pictures from a message, or 10 on its Pro and Ultra plans. Choose 1 if an app mixes them up."}</p></div>)}
            <label className="check"><input type="checkbox" checked={whole} onChange={(e) => setWhole(e.target.checked)} />
              <span className="check-words">Send the whole photo <span className="muted small">Off, the room behind is cut away first. Turn it on if a sleeve or strap goes missing.</span></span></label>
            <label className="check"><input type="checkbox" checked={details} onChange={(e) => setDetails(e.target.checked)} />
              <span className="check-words">Include product details <span className="muted small">Brand, model, material, code and shop link, so the app knows what it's looking at. {here.length ? known ? `${known} of ${here.length} ${here.length === 1 ? "has" : "have"} some. ` : "None of these has any yet: add them on a thing's page. " : ""}Never where it is or what you paid.</span></span></label>
            <div className="form-actions"><Button variant="primary" busy={busy} disabled={!here.length} hint="Choose something first" onClick={() => void make()}>
              {parts.length > 1 ? `Make ${parts.length} packs` : "Make the pack"}</Button></div>
          </section>
        </>)}
    </div>
  );
}

const APPS: Record<StudioApp, { name: string; url: string }[]> = {
  photos: [{ name: "Gemini", url: "https://gemini.google.com/app" }, { name: "ChatGPT", url: "https://chatgpt.com/" }],
  claude: [{ name: "Claude", url: "https://claude.ai/new" }],
};

function Pack({ pack, things, open, onWaiting }: { pack: StudioPack; things: StudioThing[]; open: boolean; onWaiting: (n: number) => void }) {
  const { changed, fail } = useApp();
  const [files, setFiles] = useState<{ file: File; url: string }[] | null>(null);
  const [problem, setProblem] = useState("");
  const [copied, setCopied] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [failed, setFailed] = useState<StudioFailure[]>([]);
  const [reading, setReading] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [over, setOver] = useState(false);
  const [code, setCode] = useState("");
  const claude = pack.app === "claude";
  const next = useRef(1);
  const seen = useRef(false);
  const byId = useMemo(() => new Map(things.map((t) => [t.id, t])), [things]);

  // The pictures are fetched when the pack is first looked at, so sharing and saving start at once when they're pressed.
  useEffect(() => {
    if (!open || seen.current) return;
    seen.current = true;
    void (async () => {
      try {
        const got: { file: File; url: string }[] = [];
        for (const f of pack.files) {
          const res = await fetch(f.url, { headers: APP_HEADER });
          if (!res.ok) throw new Error("One of the pictures couldn't be made.");
          const file = new File([await res.blob()], f.name, { type: "image/jpeg" });
          got.push({ file, url: URL.createObjectURL(file) });
        }
        setFiles(got);
      } catch (e) { seen.current = false; setProblem(errorText(e)); }
    })();
  }, [open, pack]);
  const urls = useRef<string[]>([]);
  urls.current = files?.map((f) => f.url) ?? [];
  useEffect(() => () => urls.current.forEach((u) => URL.revokeObjectURL(u)), []);

  async function copy(text: string, what: string) {
    try { await navigator.clipboard.writeText(text); setCopied(what); } catch { setCopied(""); setProblem("Copying was blocked. Select the prompt below and copy it."); }
  }
  function save() {
    for (const f of files ?? []) {
      const a = document.createElement("a");
      a.href = f.url;
      a.download = f.file.name;
      a.click();
    }
  }
  const sharing = useMemo(() => files?.map((f) => f.file), [files]);
  const canShare = !!sharing && typeof navigator.canShare === "function" && navigator.canShare({ files: sharing });
  async function share() {
    try { await navigator.clipboard?.writeText(pack.instructions).catch(() => undefined); await navigator.share({ files: sharing!, text: pack.instructions }); }
    catch (e) { if ((e as Error).name !== "AbortError") setProblem("Sharing didn't work. Save the pictures instead."); }
  }

  const bring = async (file: File, drawn: boolean, got: StudioResult[], bad: StudioFailure[]) => {
    const form = new FormData();
    form.append("file", file);
    for (const r of await api.post<(StudioResult | StudioFailure)[]>(`/api/studio/results?pack=${encodeURIComponent(pack.id)}${drawn ? "&drawn=true" : ""}`, form)) {
      if (r.problem === undefined) got.push(r); else bad.push(r);
    }
  };
  /** Code becomes pictures here, in the browser, and then goes the way of every other picture. */
  const bringCode = async (text: string, got: StudioResult[], bad: StudioFailure[]) => {
    const { drawings } = await api.post<{ drawings: { file: string; svg: string }[] }>("/api/studio/drawings", { pack: pack.id, code: text });
    for (const d of drawings) {
      try { await bring(new File([await rasterise(d.svg)], d.file, { type: "image/png" }), true, got, bad); }
      catch (e) { bad.push({ file: d.file, problem: e instanceof ApiError ? e.detail : errorText(e) }); }
    }
  };
  const read = async (list: File[]) => {
    if (!list.length) return false;
    setProblem("");
    if (!reading) setFailed([]);
    setReading((n) => n + list.length);
    const got: StudioResult[] = [], bad: StudioFailure[] = [];
    await pooled(list, 2, async (file) => {
      try {
        await (isCode(file) ? bringCode(await file.text(), got, bad) : bring(file, false, got, bad));
      } catch (e) { bad.push({ file: file.name, problem: e instanceof ApiError ? e.detail : errorText(e) }); }
      setReading((n) => n - 1);
    });
    setFailed((f) => [...f, ...bad]);
    setRows((rs) => {
      // What you've already looked over stays as you left it, and its things are taken.
      const fresh = got.filter((g, i) => ![...rs.map((x) => x.r), ...got.slice(0, i)].some((x) => x.photo === g.photo));
      const guesses = assign(fresh, rs.flatMap((x) => (x.id ? [x.id] : [])));
      return [...rs, ...fresh.map((r, i): Row => ({ key: next.current++, r, ...guesses[i], use: guesses[i].sure && !remarks(guesses[i], r.likely.find((l) => l.id === guesses[i].id)).length }))];
    });
    return got.length > 0;
  };
  const readRef = useRef(read);
  readRef.current = read;
  useEffect(() => {
    if (!open) return;
    const paste = (e: ClipboardEvent) => {
      const pics = [...(e.clipboardData?.files ?? [])];
      const text = e.clipboardData?.getData("text/plain") ?? "";
      if (pics.length) { e.preventDefault(); void readRef.current(pics); }
      else if (/<svg[\s>]/i.test(text) && !(e.target as HTMLElement).closest?.("textarea, input")) { e.preventDefault(); void readRef.current([asFile(text)]); }
    };
    window.addEventListener("paste", paste);
    return () => window.removeEventListener("paste", paste);
  }, [open]);

  const set = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  /** One picture per thing: saying yes to a second one takes the yes from the first. */
  const use = (row: Row, on: boolean) => setRows((rs) => rs.map((r) => (r.key === row.key ? { ...r, use: on } : on && r.id === row.id ? { ...r, use: false } : r)));
  const keep = rows.filter((r) => r.use && r.id);
  useEffect(() => { onWaiting(rows.length + reading); });
  const acceptRef = useRef(() => Promise.resolve());

  async function accept() {
    setSaving(true);
    try {
      const { before } = await api.post<{ before: { item: string; show: string | null }[] }>("/api/studio/accept", { rows: keep.map((r) => ({ item: r.id, photo: r.r.photo, picture: r.r.picture, drawn: !!r.r.drawn })) });
      const ids = keep.map((r) => r.id!);
      changed(keep.length === 1 ? `New picture for ${byId.get(ids[0])?.name ?? "it"}` : `New pictures for ${keep.length} things`, {
        scopes: ["items"], undo: { run: async () => {
          await api.post("/api/studio/show", { rows: before });
          setSaved((s) => s.filter((x) => !ids.includes(x)));
          setRows((rs) => [...keep, ...rs.map((r) => (r.id && ids.includes(r.id) ? { ...r, use: false } : r))]);
        }, done: "The earlier pictures are back.", scopes: ["items"] } });
      setSaved((s) => [...new Set([...s, ...ids])]);
      setRows((rs) => rs.filter((r) => !keep.includes(r)));
    } catch (e) { fail(e, () => acceptRef.current()); } finally { setSaving(false); }
  }

  acceptRef.current = accept;

  const bare = pack.items.filter((i) => i.whole);
  const left = pack.items.filter((i) => !saved.includes(i.id) && !rows.some((r) => r.id === i.id));
  return (
    <div className="studio-steps">
      <section className="panel" aria-labelledby={`out-${pack.id}`}>
        <h2 id={`out-${pack.id}`} className="panel-title">1. Take it to your AI app</h2>
        {bare.length > 0 && <p className="small">{bare.map((i) => i.name).join(", ")} {bare.length === 1 ? "goes" : "go"} out as the whole photo, with the room in it: {pack.whole ? "you asked for that" : "lastseen couldn't cut it out"}.</p>}
        <ul className="studio-files">{pack.files.map((f, i) => (
          <li key={f.name}>{files?.[i] ? <a href={files[i].url} download={f.name}><img src={files[i].url} alt={pack.together ? `A sheet with ${pack.items.map((x) => x.name).join(", ")}` : pack.items[i].name} width={240} height={240} loading="lazy" decoding="async" /></a>
            : <span className="sk studio-wait" role="status" aria-label="Making the picture" />}</li>))}</ul>
        <div className="row">
          {canShare && <Button variant="primary" onClick={() => void share()}>Share pictures and words</Button>}
          <Button variant={canShare ? undefined : "primary"} disabled={!files} hint="Still making the pictures" onClick={save}>Save {pack.files.length === 1 ? "the picture" : `the ${pack.files.length} pictures`}</Button>
          <Button onClick={() => void copy(pack.instructions, "words")}>{copied === "words" ? "Copied" : "Copy the prompt"}</Button>
          {pack.files.length > 1 && <a className="btn btn-ghost" href={pack.zip} download>As one zip</a>}
        </div>
        <p className="small">Attach the pictures in {APPS[pack.app].map((a, i) => <span key={a.name}>{i ? " or " : ""}<a href={a.url} target="_blank" rel="noreferrer">{a.name}</a></span>)}, paste the prompt, and {claude ? "download the file it makes, or copy its code" : "save what it makes"}.</p>
        <p className="muted small">lastseen sends nothing itself. What you attach goes to that app, under its own privacy rules.{claude && " Four drawings take it a few minutes and use more of your plan than a chat does."}</p>
        <details><summary>Show the prompt</summary><pre className="studio-words">{pack.instructions}</pre></details>
        {problem && <p className="error small" role="alert">{problem}</p>}
      </section>

      <section className={over ? "panel studio-drop over" : "panel studio-drop"} aria-labelledby={`in-${pack.id}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); void read([...e.dataTransfer.files]); }}>
        <h2 id={`in-${pack.id}`} className="panel-title">2. Bring the {claude ? "drawings" : "pictures"} back</h2>
        <div className="row">
          <PhotoPick multiple noCamera zip code label={claude ? "Choose the file…" : "Choose pictures or a zip…"} onPick={(f) => void read([...f])} />
          <span className="small muted" role="status">{reading ? `Looking at ${reading} ${reading === 1 ? "file" : "files"}…` : claude ? "Or drop it here. A picture of the drawing works too." : "Or drop them here, or paste one. Any names and any order."}</span>
        </div>
        {claude && (
          <details><summary>Paste the code instead</summary>
            <textarea className="input studio-code" rows={5} aria-label="Claude's code" placeholder="<svg …" spellCheck={false} value={code} onChange={(e) => setCode(e.target.value)} />
            <Button size="sm" disabled={!code.trim() || !!reading} hint="Paste the code first" onClick={() => { void read([asFile(code)]).then((ok) => { if (ok) setCode(""); }); }}>Read the code</Button>
          </details>)}
        {failed.map((f, i) => <p key={i} className="error small" role="alert">{f.file}: {f.problem}</p>)}
        {rows.length > 0 && (
          <>
            <p className="small">Look at each one beside your photo. {claude ? "A drawing leaves things out: check the print, the buttons and the lettering, because lastseen can't." : "AI apps often change lettering, buttons and small details, and lastseen can't check those."}</p>
            <ul className="studio-rows">{rows.map((row) => {
              const likely = row.r.likely.find((l) => l.id === row.id);
              const mine = row.id ? byId.get(row.id) : undefined;
              const notes = remarks(row, likely);
              const label = mine?.name ?? row.r.file;
              return (
                <li key={row.key} data-use={row.use}>
                  <figure><span className="plate-pic">{mine && <ThingPicture item={mine.original} />}</span><figcaption>Yours</figcaption></figure>
                  <figure><span className="plate-pic"><ThingPicture item={{ name: label, category: mine?.category ?? "clothing", color: "", photo: row.r.photo, picture: row.r.picture }} /></span>
                    <figcaption><a href={`/api/photos/${row.r.photo}`} target="_blank" rel="noreferrer" aria-label={`New, full size: ${label}`}>{row.r.drawn ? "Drawing" : "New"}, full size</a></figcaption></figure>
                  <div className="studio-say">
                    <select className="select" aria-label={`What ${row.r.file} is a picture of`} value={row.id ?? ""} onChange={(e) => set(row.key, { id: e.target.value || null, sure: true, use: false })}>
                      <option value="">Which one is this?</option>
                      {pack.items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
                    </select>
                    {notes.length ? <ul className="studio-notes">{notes.map((n) => <li key={n}>{n}</li>)}</ul> : <p className="muted small">Colour and outline are close to your photo.</p>}
                    <div className="row">
                      <Button size="sm" variant={row.use ? "primary" : undefined} aria-pressed={row.use} aria-label={`${row.use ? "Using it" : "Use it"}: ${label}`} disabled={!row.id} hint="Choose which one it is" onClick={() => use(row, !row.use)}>{row.use ? "Using it" : "Use it"}</Button>
                      {mine && <Button size="sm" variant="ghost" aria-label={`Copy “try again”: ${label}`} onClick={() => void copy(row.r.drawn ? redrawAgain(mine.name, pack.items.find((i) => i.id === mine.id)?.tag ?? "", likely?.changes ?? []) : askAgain(mine.name, likely?.changes ?? []), `again-${row.key}`)}>{copied === `again-${row.key}` ? "Copied: paste it in the same chat" : "Copy “try again”"}</Button>}
                      <Button size="sm" variant="ghost" aria-label={`Remove: ${label}`} onClick={() => setRows((rs) => rs.filter((r) => r.key !== row.key))}>Remove</Button>
                    </div>
                  </div>
                </li>);
            })}</ul>
            <div className="form-actions"><Button variant="primary" busy={saving} disabled={!keep.length || !!reading} hint="Say “Use it” to one first" onClick={() => void accept()}>
              {keep.length > 1 ? `Keep ${keep.length} new pictures` : keep[0]?.r.drawn ? "Keep the drawing" : "Keep the new picture"}</Button></div>
          </>)}
        {saved.length > 0 && <p className="small" role="status">{left.length ? `Still to come: ${left.map((i) => i.name).join(", ")}.` : rows.length ? "" : "That's the whole pack. "}<a href="#/catalog">See the catalog</a></p>}
      </section>

      <section className="panel" aria-labelledby={`shop-${pack.id}`}>
        <h2 id={`shop-${pack.id}`} className="panel-title">3. Find {pack.items.length === 1 ? "it" : "them"} in shops <span className="muted small">optional</span></h2>
        <p className="small">Your app can also search the web for the real {pack.items.length === 1 ? "product" : "products"}, so you can buy again or share the link.</p>
        <FindInShops items={pack.items.map((i) => i.id)} details={pack.details} sheet={pack.together} />
      </section>
    </div>
  );
}

const asFile = (code: string) => new File([code], "The code", { type: "text/plain" });
