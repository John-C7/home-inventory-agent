import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";

/** Views of one page (ARIA tabs): one Tab stop, arrows/Home/End move and select, and each tab controls
 * a <TabPanel>. Use <Segmented> for a choice that's a value (a setting, a field in a form). */
export function Tabs<T extends string>({ tabs, value, onChange, label, idBase }: {
  tabs: { id: T; label: string; count?: number }[]; value: T; onChange: (id: T) => void; label: string; idBase: string;
}) {
  const list = useRef<HTMLDivElement>(null);
  function onKey(e: KeyboardEvent) {
    const i = tabs.findIndex((t) => t.id === value);
    const next = e.key === "ArrowRight" ? (i + 1) % tabs.length : e.key === "ArrowLeft" ? (i - 1 + tabs.length) % tabs.length
      : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1;
    if (next < 0) return;
    e.preventDefault();
    onChange(tabs[next].id);
    list.current?.querySelectorAll<HTMLElement>("[role=tab]")[next]?.focus();
  }
  return (
    <div className="tabs" role="tablist" aria-label={label} ref={list} onKeyDown={onKey}>
      {tabs.map((t) => (
        <button key={t.id} role="tab" type="button" id={`${idBase}-tab-${t.id}`} aria-controls={`${idBase}-panel-${t.id}`}
          aria-selected={value === t.id} tabIndex={value === t.id ? 0 : -1} onClick={() => onChange(t.id)}>
          {t.label}{t.count !== undefined && <span className="count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function TabPanel({ idBase, id, children, className }: { idBase: string; id: string; children: ReactNode; className?: string }) {
  return (
    <div role="tabpanel" id={`${idBase}-panel-${id}`} aria-labelledby={`${idBase}-tab-${id}`} tabIndex={0}
      className={["tabpanel", className].filter(Boolean).join(" ")}>
      {children}
    </div>
  );
}

/** A choice of one value, as radio buttons that look like a segmented control. */
export function Segmented<T extends string>({ options, value, onChange, label, block, hideLegend = true }: {
  options: { id: T; label: string }[]; value: T; onChange: (id: T) => void; label: string; block?: boolean; hideLegend?: boolean;
}) {
  const name = useId();
  return (
    <fieldset className={block ? "segmented block" : "segmented"}>
      <legend className={hideLegend ? "sr-only" : "field"}>{label}</legend>
      {options.map((o) => (
        <label key={o.id}>
          <input type="radio" name={name} value={o.id} checked={value === o.id} onChange={() => onChange(o.id)} />
          <span>{o.label}</span>
        </label>
      ))}
    </fieldset>
  );
}
