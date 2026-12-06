import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { menuSide } from "../../lib/popover";
import { Icon, type IconName } from "./Icon";

export interface MenuAction {
  label: string;
  onSelect: () => void;
  icon?: IconName;
  danger?: boolean;
  /** a link instead of an action */
  href?: string;
  /** the link is a file to save (an export) */
  download?: boolean;
}

/** A ⋯ button with a short menu (spec 031): ↑/↓ move, Home/End jump, Enter picks, Esc or a click outside
 * closes it and puts the focus back on the button. Picking an action puts it back there too, so a dialog
 * the action opens hands the focus back to the button when it closes. */
export function MenuButton({ label, actions, className }: { label: string; actions: MenuAction[]; className?: string }) {
  const [open, setOpen] = useState(false);
  // Opens towards the side with room: a ⋯ near the left edge of a phone would push a right-aligned menu
  // off the screen, one near the right edge would make the page scroll sideways (spec 031, 375 px).
  const [side, setSide] = useState<"left" | "right">("right");
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    root.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
    const onDown = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("pointerdown", onDown);
    return () => window.removeEventListener("pointerdown", onDown);
  }, [open]);

  function close(refocus = true) {
    setOpen(false);
    if (refocus) button.current?.focus();
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const items = [...(root.current?.querySelectorAll<HTMLElement>("[role=menuitem]") ?? [])];
    const at = items.indexOf(document.activeElement as HTMLElement);
    const go = (i: number) => { e.preventDefault(); items[(i + items.length) % items.length]?.focus(); };
    if (e.key === "ArrowDown") go(at + 1);
    else if (e.key === "ArrowUp") go(at - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(items.length - 1);
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === "Tab") setOpen(false);
  }

  return (
    <div className={["menu-wrap", className].filter(Boolean).join(" ")} ref={root} onKeyDown={open ? onKey : undefined}>
      <button ref={button} type="button" className="icon-btn" aria-label={label} title={label} aria-haspopup="menu"
        aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => {
          const r = button.current?.getBoundingClientRect();
          if (r) setSide(menuSide(r.left, r.right, window.innerWidth));
          setOpen((o) => !o);
        }}>
        <Icon name="more" />
      </button>
      {open && (
        <div className={side === "right" ? "menu right" : "menu"} role="menu" id={id} aria-label={label}>
          {actions.map((a) => a.href ? (
            <a key={a.label} role="menuitem" href={a.href} tabIndex={-1} download={a.download || undefined} onClick={() => close(false)}>
              <span className="row">{a.icon && <Icon name={a.icon} size="sm" />}{a.label}</span>
            </a>
          ) : (
            <button key={a.label} type="button" role="menuitem" tabIndex={-1} className={a.danger ? "menu-item danger" : "menu-item"}
              onClick={() => { close(); a.onSelect(); }}>
              <span className="row">{a.icon && <Icon name={a.icon} size="sm" />}{a.label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

