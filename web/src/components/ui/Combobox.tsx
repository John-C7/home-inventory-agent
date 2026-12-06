import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { filterOptions, flatten, moveActive, optionMatches, type ComboOption } from "../../lib/combobox";
import { Icon } from "./Icon";

/** Type to filter a long list (places, items), grouped by room (spec 027). ARIA combobox with a listbox:
 * ↑/↓ move and wrap, Enter picks, Esc closes (and only then closes a dialog). `leading` options (later
 * slices: recent or suggested places) come first under their own heading. `filter={false}` shows `options`
 * as given (they were filtered elsewhere, e.g. by the server's search) and `onQuery` hears what's typed. */
export function Combobox({ options, value, onChange, leading, leadingLabel, placeholder, id, label, required, autoFocus, emptyText,
  filter = true, onQuery, busy }: {
  options: ComboOption[]; value: string; onChange: (id: string) => void; leading?: ComboOption[]; leadingLabel?: string;
  placeholder?: string; id?: string; label?: string; required?: boolean; autoFocus?: boolean; emptyText?: string;
  filter?: boolean; onQuery?: (query: string) => void;
  /** results for what's typed are on their way: say so instead of "Nothing matches" */
  busy?: boolean;
}) {
  const auto = useId();
  const inputId = id ?? auto;
  const listId = `${inputId}-list`;
  const [query, setQuery] = useState<string | null>(null);   // null: show the chosen option's label
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const listRef = useRef<HTMLUListElement>(null);

  const chosen = useMemo(() => options.find((o) => o.id === value) ?? leading?.find((o) => o.id === value), [options, leading, value]);
  const groups = useMemo(() => {
    const q = query ?? "";
    return filter ? filterOptions(options, q, leading, leadingLabel)
      : filterOptions(options, "", (leading ?? []).filter((o) => optionMatches(o, q)), leadingLabel);
  }, [options, query, leading, leadingLabel, filter]);
  const flat = useMemo(() => flatten(groups), [groups]);

  useEffect(() => { setActive(flat.length ? 0 : -1); }, [query, flat.length]);
  useEffect(() => {
    if (!open || active < 0) return;
    listRef.current?.querySelector<HTMLElement>(`[data-idx="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  function reset() {
    setQuery(null);
    onQuery?.("");
  }

  function pick(o: ComboOption) {
    onChange(o.id);
    reset();
    setOpen(false);
  }

  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) { setOpen(true); return; }
      setActive((a) => moveActive(flat.length, a, e.key === "ArrowDown" ? 1 : -1));
    } else if (e.key === "Enter") {
      if (open && flat[active]) {
        e.preventDefault();
        pick(flat[active]);
      }
    } else if (e.key === "Escape") {
      if (open || query !== null) {
        e.preventDefault();
        e.stopPropagation();
        setOpen(false);
        reset();
      }
    } else if (e.key === "Tab") {
      setOpen(false);
      reset();
    }
  }

  let idx = -1;
  return (
    <div className="combo">
      <input id={inputId} className="input combo-input" role="combobox" aria-expanded={open} aria-controls={listId}
        aria-autocomplete="list" aria-label={label} autoComplete="off" spellCheck={false} aria-required={required || undefined}
        data-autofocus={autoFocus ? "" : undefined}
        aria-activedescendant={open && active >= 0 ? `${inputId}-opt-${active}` : undefined}
        value={query ?? chosen?.label ?? ""} placeholder={chosen ? chosen.label : placeholder}
        onChange={(e) => { setQuery(e.target.value); onQuery?.(e.target.value); setOpen(true); }}
        onClick={() => setOpen(true)}
        onKeyDown={onKey}
        onBlur={() => { setOpen(false); reset(); }} />
      <button type="button" className="icon-btn combo-toggle" tabIndex={-1} aria-label={open ? "Close the list" : "Show the list"}
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => { setOpen((o) => !o); document.getElementById(inputId)?.focus(); }}>
        <Icon name="chevron" size="sm" />
      </button>
      {open && (
        <ul className="combo-list" id={listId} role="listbox" ref={listRef} aria-label={label}
          onMouseDown={(e) => e.preventDefault()}>
          {groups.length === 0 && <li className="combo-empty" role="presentation">{busy ? "Looking…" : emptyText ?? "Nothing matches. Try fewer letters."}</li>}
          {groups.map((g) => (
            <li key={g.label || "_"} role="presentation">
              {g.label && <div className="combo-group-label" id={`${inputId}-g-${g.label}`} aria-hidden="true">{g.label}</div>}
              <ul className="combo-group" role="group" aria-label={g.label || undefined}>
                {g.options.map((o) => {
                  idx += 1;
                  const mine = idx;
                  return (
                    <li key={o.id} id={`${inputId}-opt-${mine}`} data-idx={mine} role="option" aria-selected={mine === active}
                      className={o.id === value ? "combo-option chosen" : "combo-option"}
                      onMouseEnter={() => setActive(mine)} onClick={() => pick(o)}>
                      <span>{o.label}</span>
                      {o.hint && <span className="hint">{o.hint}</span>}
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
