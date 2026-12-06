import { useEffect, useId, useMemo, useState } from "react";
import { api, ApiError } from "../api";
import { useApp } from "../app-context";
import { borrowedDone, dueWords, inDays, lentDone, NEW_PERSON, personOptions, personValue } from "../lib/loans";
import { useMedia } from "../lib/media";
import { undoCommit } from "../lib/undo";
import type { LendResult, Place } from "../types";
import { Button, Chip, Combobox, Segmented, Sheet } from "./ui";

type Direction = "out" | "in";

const DUE_CHIPS: { label: string; days: number }[] = [{ label: "In a week", days: 7 }, { label: "In 2 weeks", days: 14 },
  { label: "In a month", days: 30 }];

/** People are places of kind `person` under Home (spec 034). */
export function peopleOf(tree: Place[]): Place[] {
  return (tree[0]?.children ?? []).filter((p) => p.kind === "person").sort((a, b) => a.name.localeCompare(b.name));
}

/** Lend… (spec 034): who has it (someone you know, or a new name) and, if you like, when you want it back. "I borrowed
 * it" records the other way round: the thing is theirs. One commit, with Undo. */
export function LendSheet({ item, open, onClose, initial = "out" }: {
  item: { id: string; name: string }; open: boolean; onClose: () => void; initial?: Direction;
}) {
  const { places, changed, fail } = useApp();
  const wide = useMedia("(min-width: 860px)");
  const ids = useId();
  const [direction, setDirection] = useState<Direction>(initial);
  const [person, setPerson] = useState("");
  const [query, setQuery] = useState("");
  const [due, setDue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    setDirection(initial);
    setPerson("");
    setQuery("");
    setDue("");
    setError("");
  }, [open, initial]);

  const people = useMemo(() => peopleOf(places), [places]);
  // a picked new name stays an option after the field forgets what was typed
  const pickedNew = person.startsWith(NEW_PERSON) ? personValue(person) : "";
  const options = useMemo(() => personOptions(people, query || pickedNew), [people, query, pickedNew]);
  const who = person ? (people.find((p) => p.id === person)?.name ?? personValue(person)) : "";
  const today = inDays(0);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!person || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.post<LendResult>("/api/loans", { item: item.id, person: personValue(person), direction, due: due || undefined });
      changed(direction === "out" ? lentDone(item.name, r.person.name, due || null) : borrowedDone(item.name, r.person.name),
        { scopes: ["items", "places"], undo: undoCommit(r.commit, ["items", "places"]) });
      onClose();
    } catch (err) {
      // a name or a date it can't take, or a thing that's already lent, is said under the form; anything else is a
      // message with Try again
      if (err instanceof ApiError && (err.status === 422 || err.status === 409)) setError(err.detail);
      else fail(err, () => submit(e));
    } finally {
      setBusy(false);
    }
  }

  const title = direction === "out" ? `Lend ${item.name}` : `Borrowed ${item.name}`;
  return (
    <Sheet open={open} title={title} onClose={onClose} side={wide ? "right" : "bottom"}>
      <form className="form lend-form" onSubmit={submit}>
        <Segmented label="Which way" block value={direction} onChange={setDirection}
          options={[{ id: "out", label: "I'm lending it" }, { id: "in", label: "I borrowed it" }]} />
        <div className="field">
          <label htmlFor={`${ids}-who`}>{direction === "out" ? "Who has it?" : "Whose is it?"}</label>
          <Combobox id={`${ids}-who`} options={options} value={person} onChange={setPerson} onQuery={setQuery} autoFocus required
            placeholder={people.length ? "Type a name: someone you know, or someone new" : "Type a name, e.g. Sam"}
            emptyText="Type their name." label={direction === "out" ? "Who has it" : "Whose it is"} />
          <span className="small muted">Just a name. lastseen keeps no phone numbers or addresses.</span>
        </div>
        <div className="field">
          <label htmlFor={`${ids}-due`}>{direction === "out" ? "When do you want it back?" : "When should it go back?"}
            <span className="muted"> (optional)</span></label>
          <div className="due-row">
            <input id={`${ids}-due`} className="input due-input" type="date" min={today} value={due} onChange={(e) => setDue(e.target.value)} />
            {due && <Button size="sm" variant="ghost" onClick={() => setDue("")}>No date</Button>}
          </div>
          <div className="chips" role="group" aria-label="Quick dates">
            {DUE_CHIPS.map((c) => {
              const value = inDays(c.days);
              return <Chip key={c.days} pressed={due === value} onClick={() => setDue(due === value ? "" : value)}>{c.label}</Chip>;
            })}
          </div>
          {due && <span className="small muted">{dueWords(due)}</span>}
        </div>
        {error && <p className="callout warn" role="alert">{error}</p>}
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!person} hint="Say who first">
            {direction === "out" ? (who ? `Lend to ${who}` : "Lend") : (who ? `Borrowed from ${who}` : "Save")}</Button>
        </div>
      </form>
    </Sheet>
  );
}
