import { useEffect, useId, useRef, useState } from "react";
import { api, ApiError, errorText } from "../api";
import { useApp } from "../app-context";
import { runDone } from "../lib/copy";
import { useMedia } from "../lib/media";
import { goLabel, missingReason, missingWhere, nowLine, skipList } from "../lib/routines";
import { undoCommit } from "../lib/undo";
import type { RunPreview } from "../types";
import { Button, ErrorState, Sheet, Skeleton } from "./ui";

export interface RunTarget { id: string; name: string }

type RunResult = { commit?: string | null; moved?: number; already_there?: number };

/** A routine as a short sheet before you go (spec 032): "Gym · 3 things". Every thing is ticked and says where it
 * is now and where it goes; untick what stays at home. "Not coming with you" lists what you'd probably miss, each
 * with Add (it comes on this run) and It's fine (hide it this time). Go writes one event with Undo. The preview is
 * `POST /api/routines/{id}/run?dry=1`, which writes nothing. */
export function RunSheet({ routine, onClose }: { routine: RunTarget | null; onClose: () => void }) {
  const { changed, fail } = useApp();
  const wide = useMedia("(min-width: 860px)");
  const [add, setAdd] = useState<string[]>([]);
  const [unticked, setUnticked] = useState<Set<string>>(new Set());
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [preview, setPreview] = useState<RunPreview | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const seq = useRef(0);
  const go = useRef<HTMLButtonElement>(null);
  const focused = useRef(false);
  const missingId = useId();
  const rid = routine?.id;
  const addKey = add.join(",");

  // What `add` was in the last preview that loaded: an Add the server refuses goes back to it.
  const goodAdd = useRef<{ rid: string; add: string[] } | null>(null);

  useEffect(() => {                   // a new routine starts clean
    setAdd([]); setUnticked(new Set()); setHidden(new Set()); setPreview(null); setError(null); focused.current = false;
    goodAdd.current = null;
  }, [rid]);

  useEffect(() => {
    if (!rid) return;
    const mine = ++seq.current;
    const asked = addKey ? addKey.split(",") : [];
    setError(null);
    api.post<RunPreview>(`/api/routines/${encodeURIComponent(rid)}/run?dry=1`, { add: asked })
      .then((p) => { if (mine === seq.current) { setPreview(p); goodAdd.current = { rid, add: asked }; } })
      .catch((e: unknown) => {
        if (mine !== seq.current) return;
        if (goodAdd.current?.rid === rid) {           // the sheet is showing: say why, and take the Add back
          fail(e);
          setAdd(goodAdd.current.add);
        } else {
          setError(e instanceof ApiError ? e : new ApiError(0, "error", errorText(e), null));
        }
      });
  }, [rid, addKey, retry]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {                   // once it has loaded, Go has the focus: Enter goes
    if (preview && !focused.current) {
      focused.current = true;
      go.current?.focus();
    }
  }, [preview]);

  const current = preview && preview.routine === rid ? preview : null;
  const moves = current ? current.moves : [];
  const ticked = new Set(moves.map((m) => m.item).filter((i) => !unticked.has(i)));
  const missing = (current ? current.missing : []).filter((m) => !hidden.has(m.item));
  const n = ticked.size;

  function toggle(id: string) {
    setUnticked((u) => {
      const next = new Set(u);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  async function run() {
    if (!routine || busy || !n) return;
    setBusy(true);
    try {
      const r = await api.post<RunResult>(`/api/routines/${encodeURIComponent(routine.id)}/run`, { skip: skipList(moves, ticked), add: add.filter((i) => ticked.has(i)) });
      changed(runDone(routine.name, r.moved ?? n, r.already_there ?? 0), { scopes: ["events", "items"], undo: undoCommit(r.commit, ["events", "items"]) });
      onClose();
    } catch (e) {
      fail(e, run);                   // the sheet stays open with your ticks
    } finally {
      setBusy(false);
    }
  }

  const title = routine ? (moves.length ? `${routine.name} · ${moves.length} ${moves.length === 1 ? "thing" : "things"}` : routine.name) : "";
  return (
    <Sheet open={!!routine} title={title} onClose={onClose} side={wide ? "right" : "bottom"}>
      {!current ? (
        error ? <ErrorState inline error={error} onRetry={() => setRetry((x) => x + 1)} title="Couldn't look at this routine" />
          : <Skeleton variant="list" count={3} label="Looking at where things are" />
      ) : (
        <div className="run-sheet">
          <p className="muted small">Untick what stays at home.</p>
          <ul className="run-rows">
            {moves.map((m) => (
              <li key={m.item}>
                <label className={ticked.has(m.item) ? "run-row" : "run-row off"}>
                  <input type="checkbox" checked={ticked.has(m.item)} onChange={() => toggle(m.item)} />
                  <span className="run-text">
                    <span className="run-name">{m.name}</span>
                    <span className="run-where">
                      {m.already_there ? `already ${m.to_phrase.slice(0, 1).toLowerCase() + m.to_phrase.slice(1)}`
                        : <>{nowLine(m.from_phrase, m.last_seen_ago)} <span aria-hidden="true">→</span><span className="sr-only">, goes</span> {m.to_phrase}</>}
                    </span>
                    {m.critical && !ticked.has(m.item) && <span className="run-critical">Critical: it stays at home</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          {missing.length > 0 && (
            <section className="callout warn run-missing" aria-labelledby={missingId}>
              <h3 id={missingId} className="run-missing-title">Not coming with you</h3>
              <ul>
                {missing.map((m) => (
                  <li key={m.item}>
                    <span className="run-text">
                      <span className="run-name">{m.name}</span>
                      <span className="run-where">{missingWhere(m)} · {missingReason(m)}</span>
                    </span>
                    <span className="row">
                      <Button size="sm" onClick={() => setAdd((a) => (a.includes(m.item) ? a : [...a, m.item]))} aria-label={`Take ${m.name} too`}>Add</Button>
                      <Button size="sm" variant="ghost" onClick={() => setHidden((h) => new Set(h).add(m.item))}
                        aria-label={`${m.name} stays: hide it this time`}>It's fine</Button>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div className="form-actions run-actions">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button ref={go} variant="primary" busy={busy} disabled={!n} hint="Tick at least one thing" onClick={run}>{goLabel(n)}</Button>
          </div>
        </div>
      )}
    </Sheet>
  );
}
