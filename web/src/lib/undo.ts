import { useCallback, useRef, useState } from "react";
import { api } from "../api";
import type { UndoSpec } from "../app-context";
import type { CommitKind } from "../types";
import { Gate } from "./gate";
import type { Scope } from "./refresh";

/** What `POST /api/commits/{sha}/undo` answers (spec 028). */
export interface UndoResult {
  commit: string;
  undoes: string;
  kind: CommitKind;
  /** "Undone: House keys → Key bowl of the entry table, Hall" */
  done: string;
  items: { id: string; name: string; location_phrase: string | null }[];
}

export const undoPath = (sha: string) => `/api/commits/${encodeURIComponent(sha)}/undo`;

/** Undo for any everyday write that answered with its commit: a retraction commit on the server, and the
 * message after it comes from the server too. No commit (nothing changed) means no Undo. */
export function undoCommit(sha: string | null | undefined, scopes?: Scope[]): UndoSpec | undefined {
  if (!sha) return undefined;
  return {
    run: () => api.post<UndoResult>(undoPath(sha)),
    done: (r) => (r as UndoResult | undefined)?.done ?? "Undone.",
    scopes,
  };
}

/** Undo for an edit on a thing's page: put the old values back (catalogue edits aren't undone on the server). */
export function undoPatch(id: string, before: Record<string, unknown>, name: string): UndoSpec {
  return {
    run: () => api.patch(`/api/items/${encodeURIComponent(id)}`, before),
    done: `Put ${name} back as it was.`,
    scopes: ["items"],
  };
}

/** Undo for an archive: bring the thing back. */
export function undoArchive(id: string, name: string): UndoSpec {
  return { run: () => api.patch(`/api/items/${encodeURIComponent(id)}`, { archived: false }), done: `${name} is back.`, scopes: ["items"] };
}

/** Safe Undo for packing items into a container (`POST /api/containers/{cid}/items` with action "put").
 * `World.undo_commit` only retracts log entries and cannot revert the `container` YAML field. */
export function undoContainerPut(
  containerId: string,
  containerName: string,
  itemIds: readonly string[],
  scopes: Scope[] = ["items", "places"],
): UndoSpec | undefined {
  if (!containerId || itemIds.length === 0) return undefined;
  const ids = [...itemIds];
  return {
    run: () =>
      api.post(`/api/containers/${encodeURIComponent(containerId)}/items`, {
        action: "remove",
        items: ids,
      }),
    done:
      ids.length === 1
        ? `Took it back out of ${containerName}`
        : `Took ${ids.length} things back out of ${containerName}`,
    scopes,
  };
}

/** In-flight guard for a screen's writes: `run(key, fn)` ignores a tap while `key` is saving, and
 * `busy(key)` disables its button. */
export function useGate() {
  const gate = useRef(new Gate());
  const [, setTick] = useState(0);
  const rerender = useCallback(() => setTick((n) => n + 1), []);
  const run = useCallback(<T,>(key: string, fn: () => Promise<T>) => gate.current.run(key, fn, rerender), [rerender]);
  const busy = useCallback((key: string) => gate.current.has(key), []);
  return { run, busy };
}
