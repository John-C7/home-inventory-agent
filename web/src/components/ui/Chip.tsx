import type { MouseEventHandler, ReactNode } from "react";
import { Icon } from "./Icon";

export type Tone = "accent" | "pin" | "ok" | "warn" | "crit" | "ink" | "solid";

/** Something you can press (a filter, a suggestion) or, without onClick, a value that was understood.
 * `pressed` makes it a toggle; `onRemove` adds a × with its own label. */
export function Chip({ children, tone, pressed, onClick, onRemove, removeLabel, title, dashed, href, disabled }: {
  children: ReactNode; tone?: Exclude<Tone, "solid">; pressed?: boolean; onClick?: MouseEventHandler; title?: string;
  onRemove?: () => void; removeLabel?: string; dashed?: boolean; href?: string;
  /** while its write is saving: a second tap does nothing */
  disabled?: boolean;
}) {
  const cls = dashed ? "chip dashed" : "chip";
  const x = onRemove && (
    <button type="button" className="chip-x" aria-label={removeLabel ?? "Remove"} title={removeLabel ?? "Remove"}
      onClick={(e) => { e.stopPropagation(); onRemove(); }}>
      <Icon name="close" size="sm" />
    </button>
  );
  if (href) return <a className={cls} data-tone={tone} href={href} title={title}>{children}</a>;
  if (onClick) {
    return (
      <button type="button" className={cls} data-tone={tone} aria-pressed={pressed} onClick={onClick} title={title}
        disabled={disabled} aria-busy={disabled || undefined}>
        {children}
      </button>
    );
  }
  return <span className={cls} data-tone={tone} title={title}>{children}{x}</span>;
}

/** A status badge you can't press: "critical", "moved", a kind of change. */
export function Pill({ children, tone, kind, title, href }: {
  children: ReactNode; tone?: Tone; kind?: string; title?: string; href?: string;
}) {
  if (href) return <a className="pill" data-tone={tone} data-kind={kind} title={title} href={href}>{children}</a>;
  return <span className="pill" data-tone={tone} data-kind={kind} title={title}>{children}</span>;
}

export function Count({ n, label }: { n: number; label?: string }) {
  return <span className="count" aria-label={label}>{n}</span>;
}
