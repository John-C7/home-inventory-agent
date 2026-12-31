import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { DeletePlaceDialog, MovePlaceDialog, type PlaceRef } from "../components/PlaceDialogs";
import { PlaceView } from "../components/PlaceView";
import { ThingPlate } from "../components/ThingPicture";
import { Async, Count, IconButton, InlineAdd, InlineText, MenuButton, Skeleton, type MenuAction } from "../components/ui";
import { useTitle } from "../lib/route";
import type { Item, Place } from "../types";


/** The room (or "away") a place sits in, so its panel opens right under that room. */
function sectionOf(tree: Place[], id: string): string | null {
  const home = tree[0];
  if (!home) return null;
  const has = (p: Place): boolean => p.id === id || p.children.some(has);
  const top = home.children.find(has);
  return top ? (top.kind === "virtual" ? "away" : top.kind === "person" ? "people" : top.id) : null;
}

const things = (n: number) => (n === 1 ? "1 thing" : `${n} things`);

/** A place's name (press it to see what's there) and its ⋯ menu: Rename (in place), Move to…, Delete,
 * Show on map (spec 031). Its own component, so a refresh doesn't take the focus away. */
function PlaceHead({ p, cls, pressed, onPress, renaming, onRenamed, actions, chip }: {
  p: Place; cls: string; pressed: boolean; onPress: () => void; renaming: boolean; onRenamed: () => void;
  actions: MenuAction[]; chip?: boolean;
}) {
  const { changed, fail } = useApp();
  const button = useRef<HTMLButtonElement>(null);
  const wasRenaming = useRef(renaming);
  useEffect(() => {
    // the name field is gone after Enter or Esc: the focus goes back to the place's name
    if (wasRenaming.current && !renaming) button.current?.focus({ preventScroll: true });
    wasRenaming.current = renaming;
  }, [renaming]);
  async function save(name: string) {
    try {
      await api.patch(`/api/locations/${encodeURIComponent(p.id)}`, { name });
      changed(`Renamed ${p.name} to ${name}. Every answer now uses the new name.`, { scopes: ["places", "items"] });
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  }
  if (renaming) {
    return (
      <InlineText value={p.name} onSave={save} label={`New name for ${p.name}`} maxLength={60} required startOpen onDone={onRenamed}
        className="place-rename">
        <span>{p.name}</span>
      </InlineText>
    );
  }
  const label: ReactNode = <>{p.name}{p.item_count > 0 && <Count n={p.item_count} label={things(p.item_count)} />}</>;
  return (
    <span className="room-head">
      <button ref={button} type="button" className={chip ? "chip spot" : cls} aria-pressed={pressed} onClick={onPress}
        aria-label={`${p.name}${p.item_count ? `, ${things(p.item_count)}` : ""}`} title={`Show what's at ${p.name}`}>
        {label}
      </button>
      <MenuButton label={`More for ${p.name}`} actions={actions} />
    </span>
  );
}

const SHOWN = 6;

/** What was last seen on this furniture or its spots, as pictures: you know a drawer by what's in it (spec 063). */
function ZoneThings({ zone, items }: { zone: Place; items: Item[] | undefined }) {
  const here = new Set([zone.id, ...zone.children.map((c) => c.id)]);
  const things = (items ?? []).filter((i) => i.last_seen && here.has(i.last_seen.location));
  if (!things.length) return null;
  return (
    <ul className="zone-things" aria-label={`Things at ${zone.name}`}>
      {things.slice(0, SHOWN).map((i) => (
        <li key={i.id}><a href={`#/item/${i.id}`} title={i.name}><ThingPlate item={i} size="s" /><span className="sr-only">{i.name}</span></a></li>
      ))}
      {things.length > SHOWN && <li className="rest" title={things.slice(SHOWN).map((i) => i.name).join(", ")}>+{things.length - SHOWN}</li>}
    </ul>
  );
}

export function PlacesPage() {
  useTitle("Places");
  const { changed, fail } = useApp();
  // The counts beside each place change whenever something moves, so item writes refresh them too.
  const q = useApi<Place[]>("/api/locations", ["places", "items"]);
  const all = useApi<Item[]>("/api/items", ["items"]);
  const [focus, setFocus] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [moving, setMoving] = useState<PlaceRef | null>(null);
  const [deleting, setDeleting] = useState<PlaceRef | null>(null);
  const panel = useRef<HTMLElement>(null);
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!focus) return;
    panel.current?.scrollIntoView({ block: "nearest", behavior: "auto" });
  }, [focus]);

  async function add(name: string, kind: string, parent: string) {
    try {
      await api.post("/api/locations", { name, kind, parent });
      changed(`Added ${name}`, { scopes: ["places"] });
    } catch (e) {
      fail(e);
      throw e;
    }
  }

  function press(p: Place) {
    opener.current = document.activeElement as HTMLElement | null;
    setFocus(focus === p.id ? null : p.id);
  }

  function closePanel() {
    setFocus(null);
    opener.current?.focus();
  }

  const actionsFor = (p: Place): MenuAction[] => {
    const ref: PlaceRef = { id: p.id, name: p.name, kind: p.kind, parent: p.parent };
    const list: MenuAction[] = [{ label: "Rename", icon: "edit", onSelect: () => setRenaming(p.id) }];
    if (p.kind === "person") {
      // a person is a name: rename them, or delete them once they have nothing of yours (spec 034)
      return [...list, { label: "Delete…", icon: "trash", danger: true, onSelect: () => setDeleting(ref) }];
    }
    if (p.kind === "zone" || p.kind === "spot") {
      list.push({ label: p.kind === "zone" ? "Move to another room…" : "Move to other furniture…", icon: "arrow", onSelect: () => setMoving(ref) });
    }
    list.push({ label: "Show on map", icon: "map", onSelect: () => undefined, href: `#/map?place=${encodeURIComponent(p.id)}` });
    if (p.id !== "elsewhere") list.push({ label: "Delete…", icon: "trash", danger: true, onSelect: () => setDeleting(ref) });
    return list;
  };

  const head = (p: Place, cls: string, chip?: boolean) => (
    <PlaceHead p={p} cls={cls} chip={chip} pressed={focus === p.id} onPress={() => press(p)}
      renaming={renaming === p.id} onRenamed={() => setRenaming(null)} actions={actionsFor(p)} />
  );

  const inline = (tree: Place[], section: string) => focus && sectionOf(tree, focus) === section && (
    <section className="panel place-inline" aria-label="The place you picked" ref={panel}>
      <IconButton icon="close" className="drawer-close" label="Close this place" onClick={closePanel} />
      <PlaceView key={focus} id={focus} headingLevel={2} onOpen={setFocus} />
    </section>
  );

  return (
    <div className="page places-page">
      <header className="page-head">
        <h1>Places</h1>
        <InlineAdd label="Room" placeholder="Room name" onAdd={(n) => add(n, "room", "home")} />
      </header>
      <p className="page-lead">Home › room › zone (a piece of furniture or storage) › spot. Press a place to see what was
        last seen there; its ⋯ menu renames, moves or deletes it.</p>

      <Async q={q} skeleton={<div className="rooms"><Skeleton variant="answer" count={3} label="Loading your places" /></div>}>{(tree) => {
        const home = tree[0];
        const rooms = home?.children.filter((c) => c.kind === "room") ?? [];
        const away = home?.children.filter((c) => c.kind === "virtual") ?? [];
        const people = (home?.children.filter((c) => c.kind === "person") ?? []).sort((a, b) => a.name.localeCompare(b.name));
        return (
          <div className="rooms">
            {rooms.map((room) => (
              // A room, then (full width) the panel of its place that's open
              <Fragment key={room.id}>
                <section className="room" aria-label={room.name}>
                  {head(room, "room-name")}
                  <div className="zones">
                    {room.children.map((zone) => (
                      <div key={zone.id} className="zone">
                        {head(zone, "zone-name")}
                        <ZoneThings zone={zone} items={all.data} />
                        <div className="spots">
                          {zone.children.map((spot) => <span key={spot.id}>{head(spot, "chip spot", true)}</span>)}
                          <InlineAdd label="Spot" placeholder="e.g. Top shelf" onAdd={(n) => add(n, "spot", zone.id)} />
                        </div>
                      </div>
                    ))}
                    <InlineAdd label="Zone" placeholder="e.g. Desk, Wardrobe" onAdd={(n) => add(n, "zone", room.id)} />
                  </div>
                </section>
                {inline(tree, room.id)}
              </Fragment>
            ))}
            <section className="room away" aria-label="Away from home">
              <span className="room-name static">Away from home</span>
              <div className="spots">
                {away.map((v) => <span key={v.id}>{head(v, "chip spot", true)}</span>)}
                <InlineAdd label="Place" placeholder="e.g. Gym locker" onAdd={(n) => add(n, "virtual", "home")} />
              </div>
            </section>
            {inline(tree, "away")}
            <section className="room away people" aria-label="People">
              <span className="room-name static">People</span>
              <p className="small muted">Who you lend things to and borrow from: just names, added when you lend something.</p>
              <div className="spots">
                {people.length === 0 && <span className="small muted">Nobody yet. Lend… on a thing's page adds them.</span>}
                {people.map((v) => (
                  <span key={v.id} className="person-chip">
                    {head(v, "chip spot", true)}
                    {!!v.open_loans && <span className="small muted">has {v.open_loans} of your things</span>}
                    {!!v.borrowed_from && <span className="small muted">you have {v.borrowed_from} of theirs</span>}
                  </span>
                ))}
              </div>
            </section>
            {inline(tree, "people")}
          </div>
        );
      }}</Async>

      <MovePlaceDialog place={moving} onClose={() => setMoving(null)} />
      <DeletePlaceDialog place={deleting} onClose={() => setDeleting(null)}
        onDeleted={(id) => { if (focus === id) setFocus(null); }} />
    </div>
  );
}
