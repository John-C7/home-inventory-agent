import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button, IconButton } from "./Button";

/** Put the cursor where you'd start typing: [data-autofocus], else the first field, never the × button. */
export function focusFirstField(root: HTMLElement | null) {
  if (!root) return;
  const target = root.querySelector<HTMLElement>("[data-autofocus]")
    ?? root.querySelector<HTMLElement>(".dialog-content :is(input:not([type=hidden]):not([disabled]), select:not([disabled]), textarea:not([disabled]))")
    ?? root.querySelector<HTMLElement>(".dialog-content :is(button:not([disabled]), [href])");
  target?.focus();
}

function useModal(open: boolean) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      focusFirstField(d);
    }
    if (!open && d.open) d.close();
  }, [open]);
  return ref;
}

/** A modal on <dialog> (focus trap, Esc and the backdrop come free). Below 640 px it's a bottom sheet. */
export function Dialog({ open, title, onClose, children, wide, lead, className }: {
  open: boolean; title: string; onClose: () => void; children: ReactNode; wide?: boolean; lead?: ReactNode; className?: string;
}) {
  const ref = useModal(open);
  const titleId = useId();
  return (
    <dialog ref={ref} className={["dialog", wide && "wide", className].filter(Boolean).join(" ")} aria-labelledby={titleId}
      onClose={onClose} onClick={(e) => e.target === ref.current && onClose()}>
      {open && (
        <div className="dialog-body">
          <header className="dialog-head">
            <h2 id={titleId}>{title}</h2>
            <IconButton icon="close" label="Close" onClick={onClose} />
          </header>
          {lead && <p className="dialog-lead">{lead}</p>}
          <div className="dialog-content form">{children}</div>
        </div>
      )}
    </dialog>
  );
}

/** A panel that slides in from the bottom (phones) or the right. */
export function Sheet({ open, title, onClose, children, side = "bottom", hideTitle }: {
  open: boolean; title: string; onClose: () => void; children: ReactNode; side?: "bottom" | "right"; hideTitle?: boolean;
}) {
  const ref = useModal(open);
  const titleId = useId();
  return (
    <dialog ref={ref} className="sheet" data-side={side} aria-labelledby={titleId}
      onClose={onClose} onClick={(e) => e.target === ref.current && onClose()}>
      {open && (
        <div className="sheet-body">
          <header className="dialog-head">
            <h2 id={titleId} className={hideTitle ? "sr-only" : undefined}>{title}</h2>
            <IconButton icon="close" label="Close" onClick={onClose} />
          </header>
          <div className="dialog-content">{children}</div>
        </div>
      )}
    </dialog>
  );
}

/** Replaces window.prompt: a titled field, saved with Enter. */
export function PromptDialog({ open, title, label, defaultValue = "", confirmLabel, placeholder, maxLength, onConfirm, onClose, lead }: {
  open: boolean; title: string; label: string; defaultValue?: string; confirmLabel: string; placeholder?: string;
  maxLength?: number; lead?: ReactNode; onConfirm: (value: string) => unknown; onClose: () => void;
}) {
  const [value, setValue] = useState(defaultValue);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) setValue(defaultValue); }, [open, defaultValue]);
  const id = useId();
  async function submit(e: FormEvent) {
    e.preventDefault();
    const v = value.trim();
    if (!v) return;
    setBusy(true);
    try {
      await onConfirm(v);
      onClose();
    } catch {
      /* the caller showed what went wrong; keep the dialog so it can be fixed */
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={open} title={title} onClose={onClose} lead={lead}>
      <form className="form" onSubmit={submit}>
        <label className="field" htmlFor={id}>
          <span>{label}</span>
          <input id={id} className="input" data-autofocus value={value} placeholder={placeholder} maxLength={maxLength}
            onChange={(e) => setValue(e.target.value)} onFocus={(e) => e.target.select()} />
        </label>
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!value.trim()} hint="Type a name first">{confirmLabel}</Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Replaces window.confirm, for the few things that can't be undone. */
export function ConfirmDialog({ open, title, body, confirmLabel, danger, onConfirm, onClose }: {
  open: boolean; title: string; body: ReactNode; confirmLabel: string; danger?: boolean;
  onConfirm: () => unknown; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} title={title} onClose={onClose}>
      <div className="dialog-lead">{body}</div>
      <div className="form-actions">
        <Button variant="ghost" onClick={onClose} data-autofocus>Keep it</Button>
        <Button variant={danger ? "danger" : "primary"} busy={busy} onClick={async () => {
          setBusy(true);
          try {
            await onConfirm();
            onClose();
          } catch {
            /* the caller showed the error */
          } finally {
            setBusy(false);
          }
        }}>{confirmLabel}</Button>
      </div>
    </Dialog>
  );
}
