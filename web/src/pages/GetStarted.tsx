import { hosted } from "../lib/host";
import { useMemo, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { Button, Card, Chip, ConfirmDialog, Icon, InlineAdd, PlaceSelect, Skeleton } from "../components/ui";
import {
  AWAY, awayKey, placeRows, ROOMS, routineOffers, splitNames, suggestPlace, templateFor, THINGS, thingRows, SKIPPED_PREF } from "../lib/setup";
import { useTitle } from "../lib/route";
import { writePref } from "../lib/theme";
import type { BulkApplyResult, Item, Place, Routine, SetupPlacesResult, Summary } from "../types";


type Step = "welcome" | "rooms" | "furniture" | "away" | "things" | "routines" | "done";
const STEPS: { id: Step; label: string }[] = [
  { id: "rooms", label: "Rooms" }, { id: "furniture", label: "Furniture" }, { id: "away", label: "Places you go" },
  { id: "things", label: "Things" }, { id: "routines", label: "Routines" }, { id: "done", label: "Done" },
];

const toggle = (list: string[], name: string) =>
  list.some((x) => x.toLowerCase() === name.toLowerCase()) ? list.filter((x) => x.toLowerCase() !== name.toLowerCase()) : [...list, name];
const has = (list: string[], name: string) => list.some((x) => x.toLowerCase() === name.toLowerCase());

/** Get started (spec 047): set up your rooms, furniture, the places you go, your things and your routines in a few
 * taps, each step one commit, or explore the sample home and later start your own without losing it. */
export function GetStartedPage() {
  useTitle("Get started");
  const { changed, fail, navigate, places } = useApp();
  const summary = useApi<Summary>("/api/summary", "all");
  const items = useApi<Item[]>("/api/items", ["items"]);
  const routines = useApi<Routine[]>("/api/routines", ["events"]);
  const [step, setStep] = useState<Step>("welcome");
  const [rooms, setRooms] = useState<Record<string, string[]>>({});
  const [away, setAway] = useState<string[]>(["Bag"]);
  const [ids, setIds] = useState<Record<string, string>>({});
  const [picked, setPicked] = useState<string[]>([]);
  const [where, setWhere] = useState<Record<string, string>>({});
  const [added, setAdded] = useState<{ id: string; name: string }[]>([]);
  const [offers, setOffers] = useState<Record<string, string[] | null>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const [made, setMade] = useState({ places: 0, things: 0, routines: 0 });

  const s = summary.data;
  const roomNames = Object.keys(rooms);
  const existingRooms = useMemo(() => existing(places, "room"), [places]);
  const owned = useMemo(() => new Set((items.data ?? []).map((i) => i.name.toLowerCase())), [items.data]);
  const fresh = !!s && s.items === 0 && s.places === 0;

  async function run<T>(key: string, fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(key);
    try {
      return await fn();
    } catch (e) {
      fail(e, () => void run(key, fn));
      return undefined;
    } finally {
      setBusy(null);
    }
  }

  function chooseRoom(name: string) {
    setRooms((r) => {
      const key = Object.keys(r).find((k) => k.toLowerCase() === name.toLowerCase());
      if (key) { const { [key]: _gone, ...rest } = r; return rest; }
      return { ...r, [name]: (templateFor(name)?.furniture ?? []).map((f) => f.name) };
    });
  }

  async function savePlaces() {
    const rows = placeRows({ rooms, away });
    if (!rows.length) { setStep("things"); return; }
    const res = await run("places", () => api.post<SetupPlacesResult>("/api/setup/places", { places: rows }));
    if (!res) return;
    setIds(res.ids);
    setMade((m) => ({ ...m, places: res.created.length }));
    changed(res.created.length ? `Set up ${res.created.length} place${res.created.length === 1 ? "" : "s"}` : "Those places were already set up",
      { scopes: ["places"] });
    setStep("things");
  }

  async function saveThings() {
    const todo = picked.filter((n) => !owned.has(n.toLowerCase()));
    if (!todo.length) { setStep("routines"); return; }
    const rows = thingRows(todo.map((n) => ({ name: n, place: where[n] ?? suggestPlace(n, ids) })));
    const res = await run("things", () => api.post<BulkApplyResult>("/api/items/bulk/apply", { rows }));
    if (!res) return;
    setAdded(res.items);
    setMade((m) => ({ ...m, things: res.added }));
    changed(res.done, { scopes: ["items", "places", "categories"] });
    const next = routineOffers(away, picked);
    setOffers(Object.fromEntries(next.map((o) => [o.name, o.things])));
    setStep("routines");
  }

  async function saveRoutines() {
    const byName = new Map([...(items.data ?? []), ...added].map((i) => [i.name.toLowerCase(), i.id]));
    const taken = new Set((routines.data ?? []).map((r) => r.name.toLowerCase()));
    let n = 0;
    for (const o of routineOffers(away, picked)) {
      const things = offers[o.name];
      if (!things?.length || taken.has(o.name.toLowerCase())) continue;
      const body = { name: o.name, kind: o.kind, place: ids[awayKey(o.away)] ?? null,
        items: things.map((t) => byName.get(t.toLowerCase())).filter(Boolean).map((id) => ({ item: id, to: null })) };
      if (!body.items.length) continue;
      const res = await run(`routine:${o.name}`, () => api.post<Routine>("/api/routines", body));
      if (!res) return;
      n += 1;
    }
    setMade((m) => ({ ...m, routines: n }));
    if (n) changed(`Saved ${n} routine${n === 1 ? "" : "s"}`, { scopes: ["events"] });
    setStep("done");
  }

  async function sample() {
    const res = await run("sample", () => api.post("/api/admin/seed"));
    if (res === undefined) return;
    changed("Loaded the sample home with four weeks of history");
    navigate("#/today");
  }

  async function leaveSample() {
    const res = await run("leave", () => api.post<{ set_aside: string }>("/api/setup/leave-sample"));
    setLeaving(false);
    if (!res) return;
    changed(`Put the sample home aside (in ${res.set_aside}). This is your own empty home now.`);
    setStep("rooms");
  }

  function skip() {
    writePref(SKIPPED_PREF, "1");
    navigate("#/");
  }

  if (!s) return <div className="page"><Skeleton variant="answer" count={2} label="Opening Get started" /></div>;
  const index = STEPS.findIndex((x) => x.id === step);

  return (
    <div className="page start-page">
      <header className="page-head">
        <div>
          <h1>Get started</h1>
          <p className="lead muted">Tell lastseen about your home once. Every step is saved as you go, and you can change all of
            it later on Places and Items.</p>
        </div>
      </header>

      {step !== "welcome" && (
        <ol className="stepper" aria-label="Steps">
          {STEPS.map((x, i) => (
            <li key={x.id} aria-current={x.id === step ? "step" : undefined} className={i < index ? "done" : undefined}>
              <span className="stepper-n" aria-hidden="true">{i < index ? <Icon name="check" size="sm" /> : i + 1}</span>{x.label}
            </li>
          ))}
        </ol>
      )}

      {step === "welcome" && (
        <div className="start-choices">
          {s.sample && (
            <Card className="start-card sample-card">
              <span className="eyebrow">You're exploring the sample home</span>
              <h2 className="panel-title">Ready for your own?</h2>
              <p className="small">lastseen puts the sample aside in a folder (nothing is deleted) and starts your home empty.</p>
              <Button variant="primary" busy={busy === "leave"} onClick={() => setLeaving(true)}>Start my own home</Button>
            </Card>
          )}
          {!s.sample && (
            <Card className="start-card">
              <span className="eyebrow">{fresh ? "Recommended" : "Your home"}</span>
              <h2 className="panel-title">{fresh ? "Set up my home" : "Add rooms, places and things"}</h2>
              <p className="small">Pick your rooms and furniture, where you go, the things you lose most and your routines. About
                five minutes, mostly tapping.</p>
              <Button variant="primary" icon="arrow" onClick={() => setStep("rooms")}>{fresh ? "Start" : "Add more"}</Button>
            </Card>
          )}
          {fresh && !hosted && (
            <Card className="start-card">
              <span className="eyebrow">Just looking</span>
              <h2 className="panel-title">Explore a sample home</h2>
              <p className="small">An invented flat with four weeks of history: a steady week of gym, office and tennis, so the
                map, Today and the Assistant page all have something to show. Start your own later from here.</p>
              <Button busy={busy === "sample"} onClick={sample}>{busy === "sample" ? "Building four weeks of history…" : "Load the sample"}</Button>
            </Card>
          )}
          {fresh && (
            <Card className="start-card quiet">
              <span className="eyebrow">Later</span>
              <h2 className="panel-title">Skip for now</h2>
              <p className="small">Add things one at a time from Find. Get started stays in the menu.</p>
              <Button variant="ghost" onClick={skip}>Skip</Button>
            </Card>
          )}
        </div>
      )}

      {step === "rooms" && (
        <section className="panel start-step" aria-labelledby="rooms-title">
          <h2 className="panel-title" id="rooms-title">Which rooms do you have?</h2>
          {existingRooms.length > 0 && <p className="small muted">Already set up: {existingRooms.join(", ")}. Picking one again adds to it.</p>}
          <div className="chip-cloud">
            {[...new Set([...ROOMS.map((r) => r.name), ...roomNames])].map((name) => (
              <Chip key={name} pressed={has(roomNames, name)} onClick={() => chooseRoom(name)}>{name}</Chip>
            ))}
            <InlineAdd label="Another room" placeholder="Nursery, attic…" onAdd={async (n) => { if (!has(roomNames, n)) chooseRoom(n); }} />
          </div>
          <Nav back={() => setStep("welcome")} next={() => setStep("furniture")} nextLabel="Next: furniture" />
        </section>
      )}

      {step === "furniture" && (
        <section className="panel start-step" aria-labelledby="furniture-title">
          <h2 className="panel-title" id="furniture-title">What's in each room?</h2>
          <p className="small muted">Furniture is where things sit. Each comes with its usual spots (shelves, drawers), which you
            can rename later.</p>
          {roomNames.length === 0 && <p className="small">No rooms picked: go back, or carry on to the places you go.</p>}
          {roomNames.map((room) => {
            const offered = [...new Set([...(templateFor(room)?.furniture.map((f) => f.name) ?? []), ...rooms[room]])];
            return (
              <div key={room} className="room-block">
                <h3 className="sub-title">{room}</h3>
                <div className="chip-cloud">
                  {offered.map((f) => {
                    const spots = templateFor(room)?.furniture.find((x) => x.name === f)?.spots ?? [];
                    return (
                      <Chip key={f} pressed={has(rooms[room], f)} title={spots.length ? `Spots: ${spots.join(", ")}` : undefined}
                        onClick={() => setRooms((r) => ({ ...r, [room]: toggle(r[room], f) }))}>
                        {f}{spots.length > 0 && <span className="muted small"> · {spots.length} spots</span>}
                      </Chip>
                    );
                  })}
                  <InlineAdd label="Other furniture" placeholder="Shelf, chest…"
                    onAdd={async (n) => setRooms((r) => ({ ...r, [room]: has(r[room], n) ? r[room] : [...r[room], n] }))} />
                </div>
              </div>
            );
          })}
          <Nav back={() => setStep("rooms")} next={() => setStep("away")} nextLabel="Next: places you go" />
        </section>
      )}

      {step === "away" && (
        <section className="panel start-step" aria-labelledby="away-title">
          <h2 className="panel-title" id="away-title">Where do things go with you?</h2>
          <p className="small muted">Your bag and car carry things; the office and the gym are where they end up. lastseen learns
            which things go where.</p>
          <div className="chip-cloud">
            {[...new Set([...AWAY.map((a) => a.name), ...away])].map((name) => (
              <Chip key={name} pressed={has(away, name)} onClick={() => setAway((a) => toggle(a, name))}>{name}</Chip>
            ))}
            <InlineAdd label="Another place" placeholder="Studio, allotment…" onAdd={async (n) => setAway((a) => has(a, n) ? a : [...a, n])} />
          </div>
          <Nav back={() => setStep("furniture")} next={savePlaces} busy={busy === "places"}
            nextLabel={`Save ${placeRows({ rooms, away }).length} places`} />
        </section>
      )}

      {step === "things" && (
        <section className="panel start-step" aria-labelledby="things-title">
          <h2 className="panel-title" id="things-title">What do you lose, or need to find fast?</h2>
          <p className="small muted">Pick some, then say where each one is right now. You can add the rest any time from Find or
            with Add many.</p>
          {THINGS.map((g) => (
            <div key={g.group} className="room-block">
              <h3 className="sub-title">{g.group}</h3>
              <div className="chip-cloud">
                {g.things.map((t) => owned.has(t.name.toLowerCase())
                  ? <Chip key={t.name} disabled title="Already in your catalogue">{t.name} <Icon name="check" size="sm" /></Chip>
                  : <Chip key={t.name} pressed={has(picked, t.name)} onClick={() => setPicked((p) => toggle(p, t.name))}>{t.name}</Chip>)}
              </div>
            </div>
          ))}
          <div className="chip-cloud">
            {picked.filter((p) => !THINGS.some((g) => g.things.some((t) => t.name.toLowerCase() === p.toLowerCase()))).map((p) => (
              <Chip key={p} pressed onClick={() => setPicked((x) => toggle(x, p))}>{p}</Chip>
            ))}
            <InlineAdd label="Other things" placeholder="drill, tape measure and two cables"
              onAdd={async (text) => setPicked((p) => splitNames(text).reduce((acc, n) => has(acc, n) ? acc : [...acc, n], p))} />
          </div>
          {picked.filter((n) => !owned.has(n.toLowerCase())).length > 0 && (
            <div className="where-now">
              <h3 className="sub-title">Where is each one now?</h3>
              <ul className="where-list">
                {picked.filter((n) => !owned.has(n.toLowerCase())).map((n) => (
                  <li key={n}>
                    <span className="where-name">{n}</span>
                    <PlaceSelect places={places} small label={`Where ${n} is now`}
                      placeholder="Not sure yet" value={where[n] ?? suggestPlace(n, ids) ?? ""}
                      onChange={(id) => setWhere((w) => ({ ...w, [n]: id }))} />
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Nav back={() => setStep("away")} next={saveThings} busy={busy === "things"}
            nextLabel={picked.filter((n) => !owned.has(n.toLowerCase())).length
              ? `Add ${picked.filter((n) => !owned.has(n.toLowerCase())).length} things` : "Next: routines"} />
        </section>
      )}

      {step === "routines" && (
        <section className="panel start-step" aria-labelledby="routines-title">
          <h2 className="panel-title" id="routines-title">Save your routines</h2>
          <p className="small muted">A routine moves its things in one tap (“Gym: water bottle, headphones, shoes”) and comes back
            with “Back home”. The Assistant page learns your week from them.</p>
          {routineOffers(away, picked).length === 0 && <p className="small">Nothing to suggest from what you picked. You can make
            routines later on Events.</p>}
          {routineOffers(away, picked).map((o) => {
            const exists = (routines.data ?? []).some((r) => r.name.toLowerCase() === o.name.toLowerCase());
            const chosen = offers[o.name] ?? null;
            return (
              <div key={o.name} className="room-block">
                <label className="check-field">
                  <input type="checkbox" disabled={exists} checked={!exists && !!chosen?.length}
                    onChange={(e) => setOffers((x) => ({ ...x, [o.name]: e.target.checked ? o.things : null }))} />
                  <b>{o.name}</b>{exists && <span className="small muted"> (you have this routine)</span>}
                </label>
                {!exists && (
                  <div className="chip-cloud">
                    {o.things.map((t) => (
                      <Chip key={t} pressed={has(chosen ?? [], t)}
                        onClick={() => setOffers((x) => ({ ...x, [o.name]: toggle(x[o.name] ?? [], t) }))}>{t}</Chip>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
          <Nav back={() => setStep("things")} next={saveRoutines} busy={!!busy?.startsWith("routine:")} nextLabel="Finish" />
        </section>
      )}

      {step === "done" && (
        <section className="panel start-step" aria-labelledby="done-title">
          <h2 className="panel-title" id="done-title">Your home is set up</h2>
          <p>{made.places} new places, {made.things} new things and {made.routines} routines.</p>
          <ol className="steps">
            <li><b>Log changes as they happen</b> for about a week: “keys in the bowl”, “going to the gym”, “back home”. The Log
              button is on every page.</li>
            <li><b>Use the map</b> to draw your rooms, if you like. It works without drawing too.</li>
            <li><b>After a week</b>, open the Assistant page and give your phone's AI chat the file it makes.</li>
          </ol>
          <div className="row wrap">
            <a className="btn btn-primary" href="#/today">Go to Today</a>
            <a className="btn" href="#/assistant">Assistant page</a>
            <Button variant="ghost" onClick={() => { setStep("rooms"); setRooms({}); setPicked([]); }}>Add more</Button>
          </div>
        </section>
      )}

      <ConfirmDialog open={leaving} title="Start your own home?" confirmLabel="Start my own home" onClose={() => setLeaving(false)}
        onConfirm={leaveSample} body={<p>The sample home and anything you changed in it go to a folder next to your data
          (<code>data/set-aside/</code>), so nothing is lost. lastseen then starts empty.</p>} />
    </div>
  );
}

function Nav({ back, next, nextLabel, busy }: { back: () => void; next: () => void; nextLabel: string; busy?: boolean }) {
  return (
    <div className="row between start-nav">
      <Button variant="ghost" icon="back" onClick={back}>Back</Button>
      <Button variant="primary" busy={busy} onClick={next}>{nextLabel}</Button>
    </div>
  );
}

function existing(places: Place[], kind: Place["kind"]): string[] {
  const out: string[] = [];
  const walk = (ps: Place[]) => ps.forEach((p) => { if (p.kind === kind) out.push(p.name); walk(p.children); });
  walk(places);
  return out;
}
