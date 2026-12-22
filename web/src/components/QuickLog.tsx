import { useContext, useEffect, useId, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { useApp } from "../app-context";
import { addTaken, both, canBoth, isStale, needsConfirm, normalise, pick, prune, repeats, type Choices } from "../lib/quicklog";
import { missingWhere } from "../lib/routines";
import { refreshKey, RefreshCtx } from "../lib/refresh";
import { dueWords } from "../lib/loans";
import { undoCommit, undoContainerPut } from "../lib/undo";
import type { UndoSpec } from "../app-context";
import type { QuickResult } from "../types";
import { Button, Chip, Icon, Pill } from "./ui";

const INTENT: Record<string, string> = {
  used: "Used", wore: "Wore", washed: "Washed", seen: "Seen at", event: "Event", return: "Way back", search: "Look for",
  lend: "Lend", borrow: "Borrowed", loan_return: "Back", home: "Lives at", check: "Not there",
};
const EXAMPLES = ["used watch and airpods", "wore office blue", "keys in the key bowl", "going to the gym", "back home",
  "lent the umbrella to sam till friday"];
/** "the flux capacitor" → "Flux capacitor": a name for the Add dialog. */
const thingName = (text: string) => {
  const t = text.replace(/^(?:(?:my|the|a|an|our|some)\s+)+/i, "").trim();
  return t.slice(0, 1).toUpperCase() + t.slice(1);
};

/** Undo for "scissors live in the kitchen drawer": put each thing's old home back (a home is a catalogue edit, which
 * the server doesn't undo; spec 034). */
export function undoHomes(r: QuickResult): UndoSpec | undefined {
  if (!r.commit || !r.was) return undefined;
  const was = r.was;
  return {
    run: () => Promise.all(Object.entries(was).map(([id, home]) => api.patch(`/api/items/${encodeURIComponent(id)}`, { home }))),
    done: "Put back where they lived before.",
    scopes: ["items"],
  };
}

/** One line of text → a preview of what will be logged → Enter to apply (spec 016). Spec 029: each
 * "or …" swaps the match, "+ both" logs both, a repeat use asks for a second Enter, the old preview fades
 * while a new one loads, Enter always sends what's typed, and a word it didn't know offers "Add". */
export function QuickLog({ autoFocus, compact, label = "Log it in words" }: { autoFocus?: boolean; compact?: boolean; label?: string }) {
  const { changed, fail, openAddItem, navigate } = useApp();
  const counters = useContext(RefreshCtx);
  const known = refreshKey(counters, ["items", "uses", "events"]);   // a new thing or a use changes the preview
  const inputId = useId();
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<QuickResult | null>(null);
  const [choices, setChoices] = useState<Choices>({});
  const [confirmed, setConfirmed] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const choiceKey = JSON.stringify(choices);

  useEffect(() => {
    const q = normalise(text);
    setAsking(false);
    if (!q) { setPreview(null); return; }
    const mine = ++seq.current;
    const t = setTimeout(() => {
      api.post<QuickResult>("/api/quick", { text: q, choices }).then((r) => {
        if (mine !== seq.current) return;
        setPreview(r);
        const kept = prune(choices, r);
        if (Object.keys(kept).length !== Object.keys(choices).length) setChoices(kept);
      }).catch((e) => {
        if (mine !== seq.current) return;
        if (e instanceof ApiError && e.code === "unknown_item") setChoices({});    // a picked thing was archived meanwhile
        else setPreview(null);
      });
    }, 180);
    return () => clearTimeout(t);
  }, [text, choiceKey, known]);

  function reset() {
    setText("");
    setPreview(null);
    setChoices({});
    setConfirmed(null);
    setAsking(false);
  }

  async function apply(e: React.FormEvent) {
    e.preventDefault();
    const q = normalise(text);
    if (!q || busy) return;                           // Enter twice logs once
    if (needsConfirm(preview, text, confirmed)) {     // "already logged today": the second Enter logs it
      setConfirmed(preview!.text);
      setAsking(true);
      return;
    }
    setBusy(true);
    try {
      const r = await api.post<QuickResult>("/api/quick", { text: q, apply: true, choices });
      if (r.intent === "search" && r.navigate) {      // "can't find my passport": lost mode, nothing written (spec 033)
        reset();
        navigate(r.navigate);
        return;
      }
      const undo =
        r.intent === "home"
          ? undoHomes(r)
          : r.container && r.commit && r.item_ids.length > 0
            ? undoContainerPut(r.container.id, r.container.name, r.item_ids)
            : undoCommit(r.commit);
      changed(r.done ?? r.summary, { undo });
      reset();
    } catch (err) {
      // Not understood: show why under the line instead of a message that goes away.
      const parsed = err instanceof ApiError && err.status === 422 ? (err.body as { parsed?: QuickResult } | null)?.parsed : undefined;
      if (parsed) setPreview({ ...parsed, applied: false });
      else fail(err);
    } finally {
      setBusy(false);
    }
  }

  const stale = !!preview && isStale(preview, text);
  const twice = repeats(preview);
  return (
    <form className={compact ? "quick compact" : "quick"} onSubmit={apply}>
      <label htmlFor={inputId} className="quick-label">{label}</label>
      <div className="quick-row">
        <input id={inputId} className="input quick-input" autoFocus={autoFocus} autoComplete="off" spellCheck={false}
          enterKeyHint="send" value={text} placeholder="used watch and airpods · keys in the key bowl"
          aria-describedby={`${inputId}-preview`}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape" && text) { e.stopPropagation(); reset(); } }} />
        <Button type="submit" variant="primary" busy={busy} disabled={!text.trim()}>
          {asking ? "Log again" : preview?.intent === "search" && !stale ? "Help me find it" : "Log it"}</Button>
      </div>
      {preview ? (
        <div id={`${inputId}-preview`} className={stale ? "quick-preview stale" : "quick-preview"} aria-live="polite" aria-busy={stale || undefined}>
          <Pill tone="solid">{INTENT[preview.intent]}</Pill>
          {preview.outfit && <Chip tone="ok">outfit: {preview.outfit.name}</Chip>}
          {preview.routine && <Chip tone="ok">routine: {preview.routine.name}</Chip>}
          {preview.intent === "return" && preview.event && <Chip tone="ok">from: {preview.event.title}</Chip>}
          {(preview.intent === "event" || preview.intent === "return") && preview.ready && (preview.items.length === 0 || !!preview.routine) && (
            <span className="small">{preview.summary}</span>)}
          {preview.intent === "search" && preview.ready && <span className="small">Enter opens lost mode: where to look first, then next.</span>}
          {preview.person && (
            <Chip tone="pin" title={preview.person.new ? `lastseen will add ${preview.person.name} to your people` : undefined}>
              {preview.intent === "borrow" ? "from" : "to"} {preview.person.name}</Chip>
          )}
          {preview.person?.new && <Pill tone="accent">new person: {preview.person.name}</Pill>}
          {preview.due && <Chip>{dueWords(preview.due)}</Chip>}
          {preview.intent === "loan_return" && preview.ready && <span className="small">{preview.summary}</span>}
          {preview.items.map((i) => {
            const pair = i.alternatives.filter((a) => canBoth(i, a));
            return (
              <span key={i.text} className="quick-item">
                {i.match ? (
                  <Chip tone="ok" title={i.match.chosen ? "You picked this" : `lastseen read “${i.text}” as this`}>
                    {[i.match, ...(i.also ?? [])].map((m) => m.name).join(" + ")}
                  </Chip>
                ) : (
                  <Chip tone="crit" onClick={() => openAddItem({ name: thingName(i.text) })} title={`lastseen doesn't know “${i.text}”. Add it as a new thing.`}>
                    <Icon name="plus" size="sm" />Add “{i.text}”
                  </Chip>
                )}
                {i.alternatives.map((a) => (
                  <Chip key={a.id} dashed onClick={() => setChoices(pick(choices, i, a.id))} title={`Log ${a.name} instead`}>or {a.name}</Chip>
                ))}
                {pair.map((a) => (
                  <Chip key={`both-${a.id}`} dashed onClick={() => setChoices(both(choices, i, a.id))}
                    title={`Log ${i.match?.name} and ${a.name}`}>{pair.length === 1 ? "+ both" : `+ ${a.name}`}</Chip>
                ))}
                {(i.used_today ?? 0) > 0 && <Pill tone="warn">already logged today ×{i.used_today}</Pill>}
              </span>
            );
          })}
          {preview.container && (
            <Chip tone="pin" title={`lastseen will pack into container “${preview.container.name}”`}>
              → inside {preview.container.name}
            </Chip>
          )}
          {!preview.container && preview.place && (
            <Chip tone="pin">
              {preview.intent === "home" ? "lives at" : preview.intent === "check" ? "not at" : "→"} {preview.place.phrase}
            </Chip>
          )}
          {preview.intent === "event" && !!preview.forgot?.length && (
            // the leaving guard (spec 032): "+ Gym card" adds it to what you typed
            <span className="quick-forgot">
              <span className="small">Not coming with you:</span>
              {preview.forgot.slice(0, 4).map((f) => (
                <Chip key={f.item} dashed title={`${missingWhere(f)}. Add it to this trip`} onClick={() => setText((t) => addTaken(t, f.name))}>
                  + {f.name}</Chip>
              ))}
            </span>
          )}
          {preview.problems.map((p) => <span key={p} className="quick-problem">{p}</span>)}
          {asking && twice.length > 0 && !stale && (
            <span className="quick-problem" role="alert">
              You already logged {twice.map((r) => r.match!.name).join(" and ")} today. Press Enter again to log {twice.length > 1 ? "them" : "it"} again.
            </span>
          )}
        </div>
      ) : compact ? <span id={`${inputId}-preview`} hidden /> : (
        <div id={`${inputId}-preview`} className="chips" aria-label="Try">
          {EXAMPLES.map((ex) => <Chip key={ex} onClick={() => setText(ex)}>{ex}</Chip>)}
        </div>
      )}
    </form>
  );
}
