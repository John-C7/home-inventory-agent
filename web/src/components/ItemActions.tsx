import type { ReactNode } from "react";
import { api } from "../api";
import { useApp } from "../app-context";
import { sightingDone, usedDone, woreDone } from "../lib/copy";
import { undoCommit, useGate } from "../lib/undo";
import type { LastSeen, Likely, LocationView } from "../types";
import { Button } from "./ui";

/** What you can do with a thing, the same on Find and on its page (spec 029). The primary action is
 * "Seen it here" when lastseen knows where it is, else "Log where it is…". Every write is one per tap and
 * has Undo (spec 028). */
export function ItemActions({ item, location, lastSeen, likely, emphasis = "primary", lastPlaceRuledOut, findHelp, noCheck, children }: {
  item: { id: string; name: string; garment?: boolean };
  location: LocationView | null;
  lastSeen: LastSeen | null;
  likely: Likely[];
  /** "secondary" on the answer cards below the best one: one primary button per screen */
  emphasis?: "primary" | "secondary";
  /** you checked where it was last seen and it wasn't there (spec 030): "Seen it here" would contradict that */
  lastPlaceRuledOut?: boolean;
  /** spec 033: "Help me find it" opens lost mode; "primary" once you've ruled a place out (then it's the one
   * primary button, and the others step down) */
  findHelp?: "primary" | "quiet";
  /** leave out "Checked — not there" (the answer card: lost mode is the way to rule places out there) */
  noCheck?: boolean;
  children?: ReactNode;
}) {
  const { openLog, openCheck, changed, fail, navigate } = useApp();
  const gate = useGate();
  // With someone (spec 034): the loan block's Got it back is the way it comes home, so no "Seen it here" at a person.
  const withPerson = location?.kind === "person";
  const known = !!lastSeen && !!location && !location.deleted && !lastPlaceRuledOut && !withPerson;

  function seenHere() {
    if (!known) return;
    void gate.run("seen", async () => {
      try {
        const r = await api.post<{ commit: string | null }>("/api/sightings", { item: item.id, location: location!.id });
        changed(sightingDone(item.name, location!.phrase), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
      } catch (e) {
        fail(e, seenHere);
      }
    });
  }

  function used() {
    void gate.run("use", async () => {
      try {
        const r = await api.post<{ commit: string | null }>("/api/uses", { items: [item.id], source: "click" });
        changed(item.garment ? woreDone([item.name]) : usedDone([item.name]), { scopes: ["uses"], undo: undoCommit(r.commit, ["uses"]) });
      } catch (e) {
        fail(e, used);
      }
    });
  }

  const help = findHelp && lastSeen && (
    <Button variant={findHelp === "primary" ? "primary" : "quiet"} icon={findHelp === "primary" ? "search" : undefined}
      onClick={() => navigate(`#/lost/${encodeURIComponent(item.id)}`)}
      title={`Where to look for ${item.name}, one place at a time`}>Help me find it</Button>
  );
  if (findHelp === "primary") emphasis = "secondary";
  if (withPerson) return <div className="item-actions">{children}</div>;
  return (
    <div className="item-actions">
      {findHelp === "primary" && help}
      {known
        ? <Button variant={emphasis} busy={gate.busy("seen")} onClick={seenHere} title={`Record a sighting at ${location!.phrase} now`}>Seen it here</Button>
        : <Button variant={emphasis} onClick={() => openLog(item.id, item.name, "moved")}>{lastPlaceRuledOut ? "Found it…" : "Log where it is…"}</Button>}
      {known && <Button onClick={() => openLog(item.id, item.name, "moved")}>Moved it…</Button>}
      <Button variant="ghost" busy={gate.busy("use")} onClick={used}>{item.garment ? "Wore it today" : "Used it today"}</Button>
      {lastSeen && !noCheck && (
        <Button variant="quiet" onClick={() => openCheck(item.id, item.name, likely)}>Checked — not there</Button>
      )}
      {findHelp === "quiet" && help}
      {children}
    </div>
  );
}
