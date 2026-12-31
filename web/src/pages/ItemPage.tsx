import { PictureVersions } from "../components/PictureVersions";
import { studioFor } from "../lib/studio";
import { useEffect, useRef, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { usePutBack } from "../components/AnswerCard";
import { DiffView } from "../components/DiffView";
import { ItemActions } from "../components/ItemActions";
import { ItemPicker } from "../components/ItemPicker";
import { LendSheet } from "../components/LendSheet";
import { LoanBlock } from "../components/LoanLine";
import { PinToggle } from "../components/PinToggle";
import { PhotoPick } from "../components/PhotoPick";
import { ProductPanel } from "../components/ProductPanel";
import { PlacePicker } from "../components/PlacePicker";
import { ThingPlate } from "../components/ThingPicture";
import { Button, CategorySelect, Count, ErrorState, Icon, InlineText, LikelyBars, Mono, Pill, Saved, Skeleton, heatStep, type Tone } from "../components/ui";
import { ago, CHANGE_LABEL, day, daysAgo, findPlace, money, SOURCE_LABEL, when } from "../format";
import { answerPlan, checkedWords, touchedWords } from "../lib/answer";
import { collectionWords } from "../lib/catalog";
import { archivedDone, placeWords } from "../lib/copy";
import { eligibleTargetContainers } from "../lib/itemsFilter";
import { cameFromApp, useTitle } from "../lib/route";
import { undoArchive, undoPatch } from "../lib/undo";
import type { Digitised, Item, ItemDetail, ItemUsage, ItemVersion, Sighting } from "../types";

const CHANGE_TONE: Record<string, Tone | undefined> = { moved: "pin", seen_again: "ok", created: "accent" };

const SEASONS = ["spring", "summer", "autumn", "winter"];

/** Save blur-only inputs when the user presses Enter. */
function blurOnEnter(e: React.KeyboardEvent<HTMLInputElement>) {
  if (e.key === "Enter") {
    e.preventDefault();
    e.currentTarget.blur();
  }
}

export function ItemPage({ id }: { id: string }) {
  const { changed, fail, categories, navigate, gitDetails, places } = useApp();
  const item = useApi<ItemDetail>(`/api/items/${id}`, ["items", "uses", "categories", "places"]);
  const allItems = useApi<Item[]>("/api/items", ["items"]);
  const versions = useApi<ItemVersion[]>(`/api/items/${id}/versions`, ["items"]);
  const sightings = useApi<Sighting[]>(`/api/items/${id}/sightings`, ["items", "places"]);
  const usage = useApi<ItemUsage>(`/api/items/${id}/usage?days=91`, ["uses"]);
  const [openDiff, setOpenDiff] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [saved, setSaved] = useState("");
  const [showUsage, setShowUsage] = useState(false);
  const [lending, setLending] = useState(false);
  const [packPick, setPackPick] = useState("");
  const { putBack, busy: putting } = usePutBack();
  const savedTimer = useRef(0);
  useEffect(() => () => window.clearTimeout(savedTimer.current), []);
  useTitle(item.data?.name ?? (item.error ? "Item not found" : "Item"));

  // Back to where you came from (Find, a place, a list); a link from elsewhere goes to Items (spec 029).
  const back = (
    <nav className="back" aria-label="Back">
      {cameFromApp()
        ? <button type="button" className="back-btn" onClick={() => history.back()}><Icon name="back" size="sm" />Back</button>
        : <a href="#/items"><Icon name="back" size="sm" />Items</a>}
    </nav>
  );
  if (!item.data && item.error) {
    return (
      <div className="page">
        {back}
        <h1 className="sr-only">{item.error.status === 404 ? "Item not found" : "This item didn't load"}</h1>
        <ErrorState error={item.error} onRetry={item.error.status === 404 ? undefined : item.reload}
          title={item.error.status === 404 ? "There's no item here" : undefined} />
      </div>
    );
  }
  const it = item.data;
  if (!it) return <div className="page">{back}<Skeleton variant="item" label="Loading the item" /></div>;
  const plan = answerPlan(it);
  const ruledOut = it.checked_not_at.filter((c) => plan.ruledOut.has(c.location));

  /** An edit, with Undo that puts the old values back (they're on screen already; spec 028), and "Saved"
   * next to the field for two seconds (spec 029). Resolves true when it saved. */
  async function patch(body: Record<string, unknown>, message: string, key = "", was?: Record<string, unknown>): Promise<boolean> {
    const current = it as unknown as Record<string, unknown>;
    const before = was ?? Object.fromEntries(Object.keys(body).map((k) => [k, current[k] ?? null]));
    try {
      const r = await api.patch<{ commit: string | null }>(`/api/items/${id}`, body);
      changed(message, { scopes: ["items"], undo: r.commit ? undoPatch(id, before, it!.name) : undefined });
      if (key) {
        setSaved(key);
        window.clearTimeout(savedTimer.current);
        savedTimer.current = window.setTimeout(() => setSaved(""), 2000);
      }
      return true;
    } catch (e) {
      fail(e, () => patch(body, message, key, was));
      return false;
    }
  }

  async function upload(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    await act("photo", async () => {
      const form = new FormData();
      form.append("file", file);
      const said = it!.photo ? `Changed the photo of ${it!.name}` : `Added a photo of ${it!.name}`;
      if (it!.garment) {
        // a garment's photo is cut out for the closet too (spec 053); without a clean outline the old picture goes
        const d = await api.post<Digitised>("/api/closet/digitise", form);
        const blank = { size: "", material: "", seasons: [], occasions: [] };
        await patch({ photo: d.photo, picture: null, wardrobe: { ...(it!.wardrobe ?? blank), picture: d.picture } }, said, "photo");
        return;
      }
      if (it!.in_collection === "desk") {
        const d = await api.post<Digitised>("/api/closet/digitise?collection=desk", form);
        await patch({ photo: d.photo, picture: d.picture }, said, "photo");
        return;
      }
      const { sha } = await api.post<{ sha: string }>("/api/photos", form);
      await patch({ photo: sha, picture: null }, said, "photo");
    });
  }

  async function uploadReceipt(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    await act("receipt", async () => {
      const form = new FormData();
      form.append("file", file);
      const { sha } = await api.post<{ sha: string }>("/api/photos", form);
      await patch({ purchase: { ...(it!.purchase ?? {}), receipt_ref: sha } }, `Kept the receipt of ${it!.name}`, "receipt");
    });
  }

  async function act(label: string, fn: () => Promise<void>) {
    if (busy) return;
    setBusy(label);
    try {
      await fn();
    } catch (e) {
      fail(e);
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="page item-page">
      {back}
      <header className="item-head">
        <ThingPlate item={{ ...it, picture: it.cutout ?? null }} />
        <div className="item-head-main">
          <p className="crumb">{it.category_path.join(" › ")}{it.tag && <> · <span className="plate-tag" title="Its tag in the catalog: type it in a search box to find it">{it.tag}</span></>}{it.in_collection && <> · <a href={collectionWords(it.in_collection).hash}>{collectionWords(it.in_collection).name}</a></>}{it.archived && <> · <Pill tone="warn">archived</Pill></>}</p>
          <div className="title-line">
            <InlineText value={it.name} label={`Rename ${it.name}`} required maxLength={80} inputClassName="title-input"
              onSave={(next) => patch({ name: next }, `Renamed ${it.name} to ${next}`, "name")}>
              <h1 tabIndex={-1}>{it.name}</h1>
            </InlineText>
            {!it.archived && <PinToggle item={it} />}
            <Saved show={saved === "name"} />
          </div>
          <DetailsLine brand={it.brand} model={it.model} color={it.color} saved={saved === "line"}
            onSave={(next) => patch(next, `Saved the details of ${it.name}`, "line")} />
        </div>
      </header>

      <div className="two-col">
        <section className="panel">
          <h2 className="panel-title">Where it is</h2>
          {it.last_seen && it.location ? (
            <>
              <p className="where big">{it.location.phrase}</p>
              {it.container_item && (
                <p className="small"><Pill tone="accent">Inside container</Pill>{" "}
                  <a href={`#/item/${it.container_item.id}`}>{it.container_item.name}</a></p>
              )}
              {it.location.deleted && <p className="muted small">That place was deleted after you last saw it there. Log where it is now.</p>}
              <p>Last seen {when(it.last_seen.at)} <span className="muted">· {ago(it.last_seen.at)} · {SOURCE_LABEL[it.last_seen.source]}</span>
                {it.last_touched && <> · <span className="touched">{touchedWords(it.last_touched)}</span></>}</p>
              {ruledOut.length > 0 && (
                <ul className="ruled-out-list">
                  {ruledOut.map((c) => (
                    <li key={c.location} className="ruled-out-line">Not at {c.phrase} <span className="muted">({checkedWords(c.at)})</span></li>
                  ))}
                </ul>
              )}
              {gitDetails && <p className="version-line muted">Saved as commit <Mono>{it.version.short}</Mono> · blob <Mono>{it.version.blob?.slice(0, 7)}</Mono></p>}
              {it.last_seen.photo && <img className="photo" src={`/api/photos/${it.last_seen.photo}`} alt={`${it.name} at ${it.location.phrase}`} />}
            </>
          ) : <p className="muted">Not seen yet.</p>}
          {it.loan && <LoanBlock loan={it.loan} item={it} />}
          {!it.loan && it.owner_place && (
            <p className="small muted">{it.owner_place.path.at(-1)}'s{it.location?.id === it.owner ? ": you gave it back" : ""}.</p>
          )}
          {it.home_place && it.status !== "with_person" && (
            <p className="home-line">
              <span className="muted">Lives at</span> <a href={`#/place/${it.home_place.id}`}>{it.home_place.phrase}</a>
              {it.away_from_home && !it.archived && (
                <Button size="sm" icon="home" busy={putting(it.id)} onClick={() => putBack([it.id])}
                  title={`Log ${it.name} back at ${it.home_place.phrase}`}>Put back</Button>
              )}
            </p>
          )}
          {it.archived
            // an archived thing can't be seen, moved or used (the API answers 404): bring it back first
            ? <p className="small muted">It's archived. Bring it back (under Details) to log where it is or a use.</p>
            : (
              <ItemActions item={it} location={it.location} lastSeen={it.last_seen} likely={it.likely} lastPlaceRuledOut={!!plan.lastRuledOut}
                findHelp={ruledOut.length > 0 ? "primary" : "quiet"}>
                {it.last_seen && it.status !== "with_person" && <a className="btn btn-ghost" href={`#/map?item=${it.id}`}>On the map</a>}
                {!it.loan && !it.owner && (
                  <Button variant="quiet" icon="person" onClick={() => setLending(true)}
                    title={`Say who you lent ${it.name} to, or that you borrowed it`}>Lend…</Button>
                )}
                {!it.loan && it.owner_place && !it.owner_place.deleted && (
                  <Button variant="quiet" icon="person" onClick={() => setLending(true)}
                    title={`You borrowed ${it.name} from ${it.owner_place.path.at(-1)} again`}>Borrow again…</Button>
                )}
              </ItemActions>
            )}
        </section>

        <section className="panel">
          <h2 className="panel-title">Likely now</h2>
          <LikelyBars likely={it.likely} order={it.search_order} checked={plan.ruledOut} />
          {it.status === "with_person" && it.loan && (
            <p className="muted small">{it.loan.person_name} has it, so lastseen doesn't guess anywhere else. When you get it
              back, Got it back puts it {it.home_place ? "where it lives" : "where it was before"}.</p>
          )}
          {it.status !== "with_person" && it.locator.hours_since_seen !== null && (
            <p className="muted small">
              {it.category_path.at(-1)} usually stay put about {it.locator.stickiness_hours} h, and a quick look finds
              them {Math.round(it.locator.search_recall * 100)}% of the time. Check in this order:{" "}
              {it.search_order.filter((z) => !plan.ruledOut.has(z)).map((z) => it.likely.find((l) => l.location === z)?.phrase).filter(Boolean).join(" → ") || "every place was checked lately"}.
            </p>
          )}
        </section>
      </div>

      <ProductPanel key={it.id} item={it} saved={saved === "product"} patch={patch} />

      {usage.data && (it.garment || usage.data.total > 0 || showUsage
        ? <UsagePanel u={usage.data} garment={it.garment} />
        : (
          <p className="track-uses small muted">
            No uses of {it.name} logged in the last {Math.round(usage.data.window_days / 7)} weeks.{" "}
            <button type="button" className="link-btn" onClick={() => setShowUsage(true)}>Track uses</button>
          </p>
        ))}

      <section className="panel">
        <h2 className="panel-title">Inventory, containers &amp; check-ups <Saved show={saved === "inventory"} /></h2>
        <div className="two-col">
          <div className="form">
            <label className="check">
              <input type="checkbox" checked={!!it.is_container} disabled={it.archived}
                onChange={(e) => void patch({ is_container: e.target.checked }, e.target.checked ? `${it.name} is now a container` : `${it.name} is no longer a container`, "inventory")} />
              Container (holds other items; moving it moves what&apos;s inside)
            </label>
            {it.is_container && !it.archived && <p className="small"><a href={`#/labels?item=${encodeURIComponent(it.id)}`}>Print a QR label for it →</a></p>}
            <label className="field"><span>Stored inside container</span>
              <select className="select" value={it.container ?? ""} disabled={it.archived}
                onChange={(e) => void patch({ container: e.target.value || null }, e.target.value ? `Packed ${it.name} inside container` : `Took ${it.name} out of container`, "inventory")}>
                <option value="">Not inside a container</option>
                {eligibleTargetContainers(allItems.data ?? [], [it.id]).map((c) => (
                  <option key={c.id} value={c.id}>{c.name}{c.location ? ` (${c.location.phrase})` : ""}</option>
                ))}
              </select>
            </label>
            {it.is_container && (
              <div className="field">
                <span>Contents <Count n={it.contents?.length ?? 0} /></span>
                {(it.contents?.length ?? 0) === 0 ? <p className="small muted">Empty container. Pack items below.</p> : (
                  <ul className="queue">
                    {it.contents!.map((c) => (
                      <li key={c.id}>
                        <a href={`#/item/${c.id}`}>{c.name}</a>
                        <Button size="sm" variant="ghost" disabled={it.archived || busy === `takeout:${c.id}`}
                          onClick={() => void act(`takeout:${c.id}`, async () => {
                            await api.post(`/api/containers/${encodeURIComponent(it.id)}/items`, { action: "remove", items: [c.id] });
                            changed(`Took ${c.name} out of ${it.name}`, {
                              scopes: ["items"],
                              undo: {
                                run: () => api.post(`/api/containers/${encodeURIComponent(it.id)}/items`, { action: "put", items: [c.id] }),
                                done: `Put ${c.name} back inside ${it.name}`,
                                scopes: ["items"],
                              },
                            });
                          })}>Take out</Button>
                      </li>
                    ))}
                  </ul>
                )}
                {!it.archived && (
                  <div className="row wrap">
                    <ItemPicker id={`pack-${it.id}`} value={packPick} items={allItems.data}
                      exclude={[it.id, ...(it.contents ?? []).map((c) => c.id)]}
                      label="Pack an item inside" placeholder="Pick item to pack inside…"
                      onChange={(pid, pname) => {
                        setPackPick("");
                        if (!pid) return;
                        const prevItem = allItems.data?.find((x) => x.id === pid);
                        const prevLoc = prevItem?.location && prevItem.location.id !== "home" && prevItem.location.kind !== "person"
                          ? prevItem.location.id : undefined;
                        void act(`pack:${pid}`, async () => {
                          await api.post(`/api/containers/${encodeURIComponent(it.id)}/items`, { action: "put", items: [pid] });
                          changed(`Packed ${pname} inside ${it.name}`, {
                            scopes: ["items"],
                            undo: {
                              run: () => api.post(`/api/containers/${encodeURIComponent(it.id)}/items`, {
                                action: "remove", items: [pid], ...(prevLoc ? { to: prevLoc } : {}),
                              }),
                              done: `Took ${pname} back out of ${it.name}`,
                              scopes: ["items"],
                            },
                          });
                        });
                      }} />
                  </div>
                )}
              </div>
            )}
          </div>
          <div className="form">
            <div className="field-row">
              <div className="field">
                <label htmlFor={`qty-${it.id}`}>Quantity</label>
                <div className="row">
                  <Button size="sm" variant="ghost" disabled={it.archived || (it.inventory?.quantity ?? 0) <= 0 || busy === "stock"}
                    onClick={() => {
                      const prevQty = it.inventory?.quantity ?? 0;
                      void act("stock", async () => {
                        await api.post(`/api/items/${encodeURIComponent(it.id)}/stock`, { delta: -1 });
                        changed(`Decreased ${it.name} stock`, {
                          scopes: ["items"],
                          undo: {
                            run: () => api.post(`/api/items/${encodeURIComponent(it.id)}/stock`, { quantity: prevQty }),
                            done: `Put ${it.name} stock back to ${prevQty}`,
                            scopes: ["items"],
                          },
                        });
                      });
                    }}>−</Button>
                  <input id={`qty-${it.id}`} className="input" type="number" min={0} max={100000}
                    disabled={it.archived}
                    defaultValue={it.inventory?.quantity ?? ""} key={`q-${it.version.commit}`}
                    onKeyDown={blurOnEnter}
                    onBlur={(e) => {
                      const next = e.target.value === "" ? null : Number(e.target.value);
                      if (next !== (it.inventory?.quantity ?? null)) {
                        void patch({ inventory: { ...(it.inventory ?? {}), quantity: next } }, `Saved stock quantity for ${it.name}`, "inventory");
                      }
                    }} />
                  <Button size="sm" variant="ghost" disabled={it.archived || busy === "stock"}
                    onClick={() => {
                      const prevQty = it.inventory?.quantity ?? 0;
                      void act("stock", async () => {
                        await api.post(`/api/items/${encodeURIComponent(it.id)}/stock`, { delta: 1 });
                        changed(`Increased ${it.name} stock`, {
                          scopes: ["items"],
                          undo: {
                            run: () => api.post(`/api/items/${encodeURIComponent(it.id)}/stock`, { quantity: prevQty }),
                            done: `Put ${it.name} stock back to ${prevQty}`,
                            scopes: ["items"],
                          },
                        });
                      });
                    }}>+</Button>
                </div>
              </div>
              <label className="field"><span>Low-stock alert at</span>
                <input className="input" type="number" min={0} max={100000}
                  disabled={it.archived}
                  defaultValue={it.inventory?.min_quantity ?? ""} key={`mq-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const next = e.target.value === "" ? null : Number(e.target.value);
                    if (next !== (it.inventory?.min_quantity ?? null)) {
                      void patch({ inventory: { ...(it.inventory ?? {}), min_quantity: next } }, `Saved low-stock alert for ${it.name}`, "inventory");
                    }
                  }} /></label>
            </div>
            <div className="field-row">
              <label className="field"><span>Unit</span>
                <input className="input" maxLength={20} placeholder="pcs, rolls, AA…"
                  disabled={it.archived}
                  defaultValue={it.inventory?.unit ?? ""} key={`u-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const next = e.target.value.trim() || null;
                    if (next !== (it.inventory?.unit ?? null)) {
                      void patch({ inventory: { ...(it.inventory ?? {}), unit: next } }, `Saved stock unit for ${it.name}`, "inventory");
                    }
                  }} /></label>
              <label className="field"><span>Condition</span>
                <select className="select" value={it.inventory?.condition ?? ""} disabled={it.archived}
                  onChange={(e) => void patch({ inventory: { ...(it.inventory ?? {}), condition: (e.target.value || null) as "new" | "good" | "fair" | "needs_repair" | null } }, `Saved condition for ${it.name}`, "inventory")}>
                  <option value="">Not set</option>
                  <option value="new">New</option>
                  <option value="good">Good</option>
                  <option value="fair">Fair</option>
                  <option value="needs_repair">Needs repair</option>
                </select></label>
            </div>
            <label className="field"><span>Check-up reminder</span>
              <select className="select" value={it.inventory?.check_every_days ? String(it.inventory.check_every_days) : ""} disabled={it.archived}
                onChange={(e) => {
                  const days = e.target.value ? Number(e.target.value) : null;
                  void patch({ inventory: { ...(it.inventory ?? {}), check_every_days: days } },
                    days ? `Remind to check ${it.name} every ${days} days` : `Cleared check-up reminder for ${it.name}`, "inventory");
                }}>
                <option value="">Off</option>
                <option value="7">Every 7 days</option>
                <option value="14">Every 14 days</option>
                <option value="30">Every 30 days</option>
                <option value="90">Every 90 days</option>
                <option value="180">Every 180 days</option>
                <option value="365">Every year</option>
              </select>
            </label>
          </div>
        </div>
      </section>

      <section className="panel">
        <h2 className="panel-title">Version history {gitDetails && <span className="muted small"><Mono>git log items/{it.id}.yaml</Mono></span>}</h2>
        {!versions.data && versions.error && <ErrorState inline error={versions.error} onRetry={versions.reload} />}
        {!versions.data && !versions.error && <Skeleton variant="list" count={3} />}
        <ol className="timeline">
          {versions.data?.map((v) => (
            <li key={v.commit} className={`tl tl-${v.change}`}>
              <span className="tl-dot" aria-hidden="true" />
              <div className="tl-body">
                <div className="tl-top">
                  <Pill tone={CHANGE_TONE[v.change]}>{CHANGE_LABEL[v.change]}</Pill>
                  <span className="tl-place">{v.phrase ?? v.message}</span>
                  {v.event && <Pill kind="trip" href="#/events" title="Moved by this event, in the same commit as everything else it moved">{v.event.title}</Pill>}
                </div>
                <div className="tl-meta">
                  {when(v.committed_at)}
                  {gitDetails && <> · commit <Mono title={v.commit}>{v.short}</Mono> · blob <Mono title={v.blob ?? ""}>{v.blob?.slice(0, 7)}</Mono></>}
                  <button type="button" className="link-btn" aria-expanded={openDiff === v.commit}
                    onClick={() => setOpenDiff(openDiff === v.commit ? null : v.commit)}>
                    {openDiff === v.commit ? "Hide the change" : "Show the change"}
                  </button>
                </div>
                {openDiff === v.commit && <DiffView commit={v.commit} path={`items/${it.id}.yaml`} />}
              </div>
            </li>
          ))}
        </ol>
      </section>

      <div className="two-col">
        <section className="panel">
          <h2 className="panel-title">Sightings</h2>
          {!sightings.data && sightings.error && <ErrorState inline error={sightings.error} onRetry={sightings.reload} />}
          {sightings.data?.length === 0 && <p className="muted small">No sightings yet.</p>}
          <div className="table-wrap">
          <table className="table compact">
            <thead><tr><th>When</th><th>Place</th><th>How</th></tr></thead>
            <tbody>
              {sightings.data?.map((s) => (
                <tr key={s.id}>
                  <td>{day(s.seen_at)} <span className="muted">{when(s.seen_at).slice(-5)}</span></td>
                  <td>{s.phrase}{s.note && <span className="muted"> · {s.note}</span>}</td>
                  <td className="muted">{SOURCE_LABEL[s.source]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </section>

        <section className="panel">
          <h2 className="panel-title">Details</h2>
          <form className="form" onSubmit={(e) => e.preventDefault()}>
            <label className="field"><span>Category <Saved show={saved === "category"} /></span>
              <CategorySelect categories={categories} value={it.category}
                onChange={(c) => patch({ category: c }, `Moved ${it.name} to another category`, "category")} />
            </label>
            <div className="field">
              <label htmlFor={`home-${it.id}`}>Lives at <Saved show={saved === "home"} />
                <em className="muted"> (where it belongs: Organise lists it when it's somewhere else)</em></label>
              <div className="home-field">
                <PlacePicker id={`home-${it.id}`} value={it.home ?? ""} itemId={it.id} label={`Where ${it.name} lives`}
                  placeholder="Type a place: kitchen drawer, key bowl…"
                  onChange={(lid) => lid !== it.home && void patch({ home: lid }, `${it.name} lives ${placeWords(findPlace(places, lid))}`, "home")} />
                {it.home && <Button size="sm" variant="ghost" onClick={() => void patch({ home: null }, `${it.name} has no home now`, "home")}>Clear</Button>}
              </div>
            </div>
            <label className="field"><span>Notes <Saved show={saved === "notes"} /></span>
              <textarea className="input notes" rows={3} maxLength={1000} defaultValue={it.notes} key={`n-${it.version.commit}`}
                placeholder="Where it tends to end up, what it goes with…"
                onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) e.currentTarget.blur(); }}
                onBlur={(e) => {
                  const next = e.target.value.trim();
                  if (next !== it.notes) void patch({ notes: next }, `Saved the notes for ${it.name}`, "notes");
                }} />
            </label>
            <div className="field">
              <span>Photo <Saved show={saved === "photo"} /></span>
              <div className="photo-field">
                <PhotoPick size="sm" busy={busy === "photo"} label={it.photo ? "Change photo" : "Add photo"} onPick={(f) => void upload(f)} />
                {(it.photo || it.cutout) && <Button size="sm" variant="ghost" onClick={() => void patch({ photo: null, picture: null, ...(it.wardrobe?.picture ? { wardrobe: { ...it.wardrobe, picture: null } } : {}) }, `Removed the photo of ${it.name}`, "photo")}>Remove</Button>}
                <span className="small muted">Location data is removed from photos.</span>
              </div>
              {(it.versions?.length ?? 0) > 1 && <PictureVersions item={it} />}
              {it.in_collection && (it.photo || it.cutout) && <a className="small" href={studioFor([it.id])}>Make it a shop-style picture</a>}
            </div>
            {!it.garment && (
              <label className="field"><span>In the catalog <Saved show={saved === "collection"} /></span>
                <select className="select" value={it.collection ?? ""} onChange={(e) => {
                  const collection = e.target.value || null;
                  void patch({ collection }, collection === "desk" ? `${it.name} is on the desk` : collection === "none" ? `${it.name} is off the desk` : `${it.name} goes by its category`, "collection");
                }}>
                  <option value="">By its category{!it.collection && (it.in_collection === "desk" ? " (on the desk)" : " (not in it)")}</option>
                  <option value="desk">On the desk</option>
                  <option value="none">Not on the desk</option>
                </select></label>
            )}
            <label className="field"><span>Other names</span>
              <input className="input" defaultValue={it.aliases.join(", ")} key={`a-${it.version.commit}`}
                onKeyDown={blurOnEnter}
                onBlur={(e) => {
                  const next = e.target.value.split(",").map((x) => x.trim()).filter(Boolean);
                  if (next.join() !== it.aliases.join()) patch({ aliases: next }, `Saved other names for ${it.name}`);
                }} />
            </label>
            <label className="field"><span>Tags</span>
              <input className="input" defaultValue={it.tags.join(", ")} key={`t-${it.version.commit}`}
                onKeyDown={blurOnEnter}
                onBlur={(e) => {
                  const next = e.target.value.split(",").map((x) => x.trim()).filter(Boolean);
                  if (next.join() !== it.tags.join()) patch({ tags: next }, `Saved the tags for ${it.name}`);
                }} />
            </label>
            <div className="field-row">
              <label className="field"><span>Price paid</span>
                <input className="input" type="number" min={0} step="0.01" defaultValue={it.purchase?.price ?? ""} key={`p-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const price = e.target.value === "" ? null : Number(e.target.value);
                    if (price !== (it.purchase?.price ?? null)) patch({ purchase: { ...(it.purchase ?? {}), price, currency: it.purchase?.currency ?? "EUR" } }, `Saved the price of ${it.name}`);
                  }} /></label>
              <label className="field"><span>Currency</span>
                <select className="select" value={it.purchase?.currency ?? "EUR"} disabled={!it.purchase?.price}
                  onChange={(e) => patch({ purchase: { ...(it.purchase ?? {}), currency: e.target.value } }, `Saved the currency for ${it.name}`)}>
                  {["EUR", "INR", "USD", "GBP"].map((c) => <option key={c}>{c}</option>)}
                </select></label>
              <label className="field"><span>Purchase date</span>
                <input className="input" type="date" defaultValue={it.purchase?.date ?? ""} key={`pd-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const date = e.target.value || null;
                    if (date !== (it.purchase?.date ?? null)) patch({ purchase: { ...(it.purchase ?? {}), date } }, `Saved purchase date for ${it.name}`);
                  }} /></label>
            </div>
            <div className="field-row">
              <label className="field"><span>Serial number</span>
                <input className="input" maxLength={100} defaultValue={it.purchase?.serial ?? ""} key={`sn-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const serial = e.target.value.trim() || null;
                    if (serial !== (it.purchase?.serial ?? null)) patch({ purchase: { ...(it.purchase ?? {}), serial } }, `Saved serial for ${it.name}`);
                  }} /></label>
              <label className="field"><span>Warranty until</span>
                <input className="input" type="date" defaultValue={it.purchase?.warranty_until ?? ""} key={`wu-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const warranty_until = e.target.value || null;
                    if (warranty_until !== (it.purchase?.warranty_until ?? null)) patch({ purchase: { ...(it.purchase ?? {}), warranty_until } }, `Saved warranty date for ${it.name}`);
                  }} /></label>
              <label className="field"><span>Retailer</span>
                <input className="input" maxLength={80} defaultValue={it.purchase?.retailer ?? ""} key={`ret-${it.version.commit}`}
                  onKeyDown={blurOnEnter}
                  onBlur={(e) => {
                    const retailer = e.target.value.trim() || null;
                    if (retailer !== (it.purchase?.retailer ?? null)) patch({ purchase: { ...(it.purchase ?? {}), retailer } }, `Saved retailer for ${it.name}`);
                  }} /></label>
            </div>
            <div className="field">
              <span>Receipt <Saved show={saved === "receipt"} /></span>
              <div className="photo-field">
                <PhotoPick size="sm" busy={busy === "receipt"} label={it.purchase?.receipt_ref ? "Change receipt" : "Add a photo of the receipt"} onPick={(f) => void uploadReceipt(f)} />
                {it.purchase?.receipt_ref && (
                  <>
                    <a className="btn btn-small btn-ghost" href={`/api/photos/${it.purchase.receipt_ref}`} target="_blank" rel="noreferrer">Open</a>
                    <Button size="sm" variant="ghost" onClick={() => void patch({ purchase: { ...it.purchase, receipt_ref: null } }, `Removed the receipt of ${it.name}`, "receipt")}>Remove</Button>
                  </>
                )}
                <a className="small" href="#/report">Contents report</a>
              </div>
            </div>
            {it.garment && (
              <>
                <label className="field"><span>Size</span>
                  <input className="input" defaultValue={it.wardrobe?.size ?? ""} key={`s-${it.version.commit}`}
                    onKeyDown={blurOnEnter}
                    onBlur={(e) => e.target.value !== (it.wardrobe?.size ?? "") && patch({ wardrobe: { ...(it.wardrobe ?? {}), size: e.target.value } }, `Saved the size of ${it.name}`)} /></label>
                <fieldset className="field seasons">
                  <legend>Seasons <em className="muted">(none ticked = all year)</em></legend>
                  <div className="row">
                    {SEASONS.map((sn) => (
                      <label key={sn} className="check">
                        <input type="checkbox" checked={it.wardrobe?.seasons.includes(sn) ?? false} onChange={(e) => {
                          const cur = it.wardrobe?.seasons ?? [];
                          const next = e.target.checked ? [...cur, sn] : cur.filter((x) => x !== sn);
                          patch({ wardrobe: { ...(it.wardrobe ?? {}), seasons: next } }, `Saved the seasons for ${it.name}`);
                        }} />{sn}</label>
                    ))}
                  </div>
                </fieldset>
                <label className="field"><span>Occasions <em className="muted">(comma separated: work, casual, sport…)</em></span>
                  <input className="input" defaultValue={it.wardrobe?.occasions.join(", ") ?? ""} key={`o-${it.version.commit}`}
                    onKeyDown={blurOnEnter}
                    onBlur={(e) => {
                      const next = e.target.value.split(",").map((x) => x.trim()).filter(Boolean);
                      if (next.join() !== (it.wardrobe?.occasions ?? []).join()) patch({ wardrobe: { ...(it.wardrobe ?? {}), occasions: next } }, `Saved the occasions for ${it.name}`);
                    }} /></label>
              </>
            )}
            <label className="check">
              <input type="checkbox" checked={it.importance === "critical"}
                onChange={(e) => patch({ importance: e.target.checked ? "critical" : "normal" }, e.target.checked ? `Marked ${it.name} as critical` : `${it.name} is no longer critical`)} />
              Critical item
            </label>
            <div className="danger-zone">
              {it.archived ? (
                <>
                  <Button onClick={() => patch({ archived: false }, `${it.name} is back.`)}>Bring it back</Button>
                  <span className="small muted">Archived things are hidden from Find and the lists.</span>
                </>
              ) : (
                <>
                  <Button variant="danger" busy={busy === "archive"} onClick={() => act("archive", async () => {
                    await api.del(`/api/items/${id}`);
                    changed(archivedDone(it.name), { scopes: ["items"], undo: undoArchive(it.id, it.name) });
                    navigate("#/items");
                  })}>Archive</Button>
                  <span className="small muted">Hides it everywhere; you can undo it from the message.</span>
                </>
              )}
            </div>
          </form>
        </section>
      </div>
      {!it.loan && <LendSheet item={it} open={lending} onClose={() => setLending(false)} initial={it.owner ? "in" : "out"} />}
    </div>
  );
}

/** 13 weeks of use as a calendar: columns are weeks, rows are Monday–Sunday. */
function UsagePanel({ u, garment }: { u: ItemUsage; garment: boolean }) {
  const first = new Date(u.calendar[0].date);
  const lead = (first.getDay() + 6) % 7;        // Monday-first
  const cells = [...Array(lead).fill(null), ...u.calendar];
  const max = Math.max(1, ...u.calendar.map((c) => c.count));
  const verb = garment ? "Worn" : "Used";
  return (
    <section className="panel">
      <h2 className="panel-title">{verb} <span className="muted small">last {Math.round(u.window_days / 7)} weeks</span></h2>
      <div className="usage-panel">
        <div className="calendar" role="img" aria-label={`${verb} on ${u.calendar.filter((c) => c.count).length} of the last ${u.window_days} days`}>
          {cells.map((c, i) => c ? (
            <span key={c.date} className="cal" title={`${c.date}: ${c.count}`} data-heat={heatStep(c.count, max) || undefined} />
          ) : <span key={`pad-${i}`} className="cal pad" />)}
        </div>
        <dl className="facts compact-facts">
          <dt>Total</dt><dd>{u.total} {u.total === 1 ? "time" : "times"} on {u.days_used} days</dd>
          <dt>Per week</dt><dd>{u.per_week}</dd>
          <dt>Streak</dt><dd>{u.streak ? `${u.streak} day${u.streak > 1 ? "s" : ""}` : "–"}</dd>
          <dt>Last</dt><dd>{u.last_used ? `${daysAgo(u.last_used.slice(0, 10))} · ${when(u.last_used)}` : "never"}</dd>
          {u.cost_per_use !== null && <><dt>Cost per {garment ? "wear" : "use"}</dt><dd>{money(u.cost_per_use, u.currency)}</dd></>}
        </dl>
      </div>
    </section>
  );
}

/** "Apple · 70W USB-C · white" with a pencil: brand, model and colour in one go (spec 029). */
function DetailsLine({ brand, model, color, saved, onSave }: {
  brand: string; model: string; color: string; saved: boolean;
  onSave: (next: { brand: string; model: string; color: string }) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ brand, model, color });
  const [busy, setBusy] = useState(false);
  const pencil = useRef<HTMLButtonElement>(null);
  const first = useRef<HTMLInputElement>(null);
  const wasEditing = useRef(false);
  useEffect(() => { if (!editing) setDraft({ brand, model, color }); }, [brand, model, color, editing]);
  useEffect(() => {
    if (editing) first.current?.focus();
    else if (wasEditing.current) pencil.current?.focus();
    wasEditing.current = editing;
  }, [editing]);

  const line = [brand, model, color].filter(Boolean).join(" · ");
  if (!editing) {
    return (
      <p className="details-line">
        <span className={line ? "muted" : "muted small"}>{line || "No brand, model or colour yet"}</span>
        <button ref={pencil} type="button" className="icon-btn" aria-label="Edit the brand, model and colour"
          title="Edit the brand, model and colour" onClick={() => setEditing(true)}><Icon name="edit" size="sm" /></button>
        <Saved show={saved} />
      </p>
    );
  }
  const changedAny = draft.brand.trim() !== brand || draft.model.trim() !== model || draft.color.trim() !== color;
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!changedAny) { setEditing(false); return; }
    setBusy(true);
    const ok = await onSave({ brand: draft.brand.trim(), model: draft.model.trim(), color: draft.color.trim() });
    setBusy(false);
    if (ok) setEditing(false);
  }
  return (
    <form className="details-edit" onSubmit={submit}
      onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setEditing(false); } }}>
      <label className="field"><span>Brand</span>
        <input ref={first} className="input" value={draft.brand} maxLength={80} disabled={busy}
          onChange={(e) => setDraft({ ...draft, brand: e.target.value })} /></label>
      <label className="field"><span>Model</span>
        <input className="input" value={draft.model} maxLength={80} disabled={busy}
          onChange={(e) => setDraft({ ...draft, model: e.target.value })} /></label>
      <label className="field"><span>Colour</span>
        <input className="input" value={draft.color} maxLength={40} disabled={busy}
          onChange={(e) => setDraft({ ...draft, color: e.target.value })} /></label>
      <div className="form-actions start">
        <Button type="submit" size="sm" variant="primary" busy={busy}>Save</Button>
        <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
      </div>
    </form>
  );
}
