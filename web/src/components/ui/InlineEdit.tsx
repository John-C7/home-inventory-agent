import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "./Button";
import { Icon } from "./Icon";

/** "Saved" for a moment after an edit (spec 029). The live region is always there, so a screen reader
 * hears it when the word appears. */
export function Saved({ show }: { show: boolean }) {
  return (
    <span className="saved" role="status" aria-live="polite">
      {show && <><Icon name="check" size="sm" />Saved</>}
    </span>
  );
}

/** A value with a pencil: the pencil swaps in a field, Enter (or leaving the field) saves, Esc cancels.
 * `onSave` resolves true when it saved; on false the field stays open with what was typed. */
export function InlineText({ value, onSave, label, children, className, inputClassName, maxLength, required, placeholder,
  startOpen, onDone }: {
  value: string; onSave: (next: string) => Promise<boolean>; label: string; children: ReactNode; className?: string;
  inputClassName?: string; maxLength?: number; required?: boolean; placeholder?: string;
  /** open as a field straight away (a menu's "Rename", spec 031) */
  startOpen?: boolean;
  /** told when the field closes, saved or not */
  onDone?: () => void;
}) {
  const [editing, setEditing] = useState(!!startOpen);
  const [draft, setDraft] = useState(value);
  const [busy, setBusy] = useState(false);
  const pencil = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const reopened = useRef(false);
  const live = useRef(false);            // false once closed: a blur after Esc mustn't save

  useEffect(() => { if (!editing) setDraft(value); }, [value, editing]);
  useEffect(() => {
    live.current = editing;
    if (editing) input.current?.select();
    else if (reopened.current) pencil.current?.focus();
  }, [editing]);

  async function save() {
    const next = draft.trim();
    if (busy || !live.current) return;
    if (next === value.trim() || (required && !next)) {
      close();
      return;
    }
    setBusy(true);
    const ok = await onSave(next).catch(() => false);
    setBusy(false);
    if (ok) close();
  }
  function close() {
    live.current = false;
    reopened.current = true;
    setEditing(false);
    onDone?.();
  }

  if (!editing) {
    return (
      <div className={["inline-edit", className].filter(Boolean).join(" ")}>
        {children}
        <button ref={pencil} type="button" className="icon-btn inline-edit-pencil" aria-label={label} title={label}
          onClick={() => setEditing(true)}>
          <Icon name="edit" size="sm" />
        </button>
      </div>
    );
  }
  return (
    <form className={["inline-edit editing", className].filter(Boolean).join(" ")}
      onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <input ref={input} className={["input", inputClassName].filter(Boolean).join(" ")} value={draft} aria-label={label}
        maxLength={maxLength} required={required} placeholder={placeholder} disabled={busy}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); } }}
        onBlur={(e) => {
          // leaving for the form's own buttons isn't leaving
          if (e.currentTarget.form?.contains(e.relatedTarget as Node | null)) return;
          void save();
        }} />
      {/* Pressing these keeps the cursor in the field: Safari doesn't focus a pressed button, so the field's
          blur would otherwise see no relatedTarget and save before Cancel runs. */}
      <Button type="submit" size="sm" variant="primary" busy={busy} onMouseDown={(e) => e.preventDefault()}>Save</Button>
      <Button size="sm" variant="ghost" onMouseDown={(e) => e.preventDefault()} onClick={close}>Cancel</Button>
    </form>
  );
}


