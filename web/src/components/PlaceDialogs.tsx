import { useEffect, useId, useMemo, useState } from "react";
import { api, ApiError, errorText } from "../api";
import { useApp } from "../app-context";
import type { ComboOption } from "../lib/combobox";
import type { Place, PlaceUpdated } from "../types";
import { Button, Combobox, Dialog } from "./ui";

export interface PlaceRef { id: string; name: string; kind: string; parent?: string | null }

const NOUN: Record<string, string> = { room: "room", zone: "piece of furniture", spot: "spot", virtual: "place", person: "person" };

function flat(tree: Place[]): Place[] {
  return tree.flatMap((p) => [p, ...flat(p.children)]);
}

/** Delete a place (spec 031). A place still in use can't go: the server says what uses it (things, photos,
 * routines, lists), and the dialog shows that sentence instead of closing. */
export function DeletePlaceDialog({ place, onClose, onDeleted }: {
  place: PlaceRef | null; onClose: () => void; onDeleted?: (id: string) => void;
}) {
  const { changed } = useApp();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { setProblem(null); }, [place?.id]);

  async function remove() {
    if (!place) return;
    setBusy(true);
    setProblem(null);
    try {
      await api.del(`/api/locations/${encodeURIComponent(place.id)}`);
      changed(`Deleted ${place.name}. Its history stays in the diary.`, { scopes: ["places", "items"] });
      onDeleted?.(place.id);
      onClose();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.detail : errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!place} onClose={onClose} title={place ? `Delete ${place.name}?` : "Delete"}
      lead={place?.kind === "person"
        ? `${place.name} goes from your people. Their loans stay in the diary. Someone who has something of yours, or whose thing you have, can't be deleted.`
        : place ? `${place.name} goes from your places and the plan. Its history stays in the diary. A place that things, photos, routines or lists still use can't be deleted.` : undefined}>
      {problem && <p className="callout warn" role="alert">{problem}</p>}
      <div className="form-actions">
        <Button variant="ghost" onClick={onClose} data-autofocus>Keep it</Button>
        <Button variant="danger" icon="trash" busy={busy} onClick={remove}>Delete {place?.name}</Button>
      </div>
    </Dialog>
  );
}

/** Move a piece of furniture to another room, or a spot to another piece of furniture (spec 031). What's on
 * it moves with it; the server says when it had to come off the plan. */
export function MovePlaceDialog({ place, onClose, onMoved }: {
  place: PlaceRef | null; onClose: () => void; onMoved?: (res: PlaceUpdated) => void;
}) {
  const { places, changed } = useApp();
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const fieldId = useId();
  useEffect(() => { setTarget(""); setProblem(null); }, [place?.id]);

  const options = useMemo<ComboOption[]>(() => {
    if (!place) return [];
    const all = flat(places);
    const roomOf = (p: Place) => all.find((r) => r.id === p.parent)?.name;
    if (place.kind === "zone") {
      return all.filter((p) => p.kind === "room" && p.id !== place.parent).map((p) => ({ id: p.id, label: p.name }));
    }
    if (place.kind === "spot") {
      return all.filter((p) => p.kind === "zone" && p.id !== place.parent)
        .map((p) => ({ id: p.id, label: p.name, group: roomOf(p), keywords: roomOf(p) }));
    }
    return [];
  }, [place, places]);
  const dest = options.find((o) => o.id === target);

  async function move() {
    if (!place || !target) return;
    setBusy(true);
    setProblem(null);
    try {
      const res = await api.patch<PlaceUpdated>(`/api/locations/${encodeURIComponent(place.id)}`, { parent: target });
      const where = dest ? `${dest.label}${dest.group ? `, ${dest.group}` : ""}` : "its new place";
      const note = res.warnings?.length ? ` ${res.warnings.map((w) => w.detail).join(" ")}` : "";
      const things = (p: Place): number => p.item_count + p.children.reduce((n, c) => n + things(c), 0);
      const full = flat(places).find((p) => p.id === place.id);
      const along = !full || things(full) > 0 ? " What's on it moved too." : "";
      changed(`Moved ${place.name} to ${where}.${along}${note}`, { scopes: ["places", "items"] });
      onMoved?.(res);
      onClose();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.detail : errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const kind = place ? NOUN[place.kind] ?? "place" : "place";
  return (
    <Dialog open={!!place} onClose={onClose} title={place ? `Move ${place.name}` : "Move"}
      lead={place?.kind === "zone" ? `Pick the room this ${kind} is in now. Its spots and what's on it come along.`
        : `Pick the piece of furniture this ${kind} is part of now. What's on it comes along.`}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); void move(); }}>
        <div className="field">
          <label htmlFor={fieldId}>{place?.kind === "zone" ? "Room" : "Piece of furniture"}</label>
          <Combobox id={fieldId} options={options} value={target} onChange={setTarget} autoFocus required
            placeholder={place?.kind === "zone" ? "Type a room…" : "Type a piece of furniture…"}
            emptyText={options.length ? undefined : "There's nowhere else to put it yet. Add a place on this page first."} />
        </div>
        {problem && <p className="callout warn" role="alert">{problem}</p>}
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!target} hint="Pick where it goes">Move it</Button>
        </div>
      </form>
    </Dialog>
  );
}
