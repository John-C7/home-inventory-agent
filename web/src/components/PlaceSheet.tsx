import { useEffect, useId, useRef, useState } from "react";
import { useMedia } from "../lib/media";
import { PlaceView } from "./PlaceView";
import { Icon, IconButton } from "./ui";

export const WIDE = "(min-width: 1100px)";

/** The place you tapped on the map (spec 031). Under 1100 px it's a sheet along the bottom that doesn't
 * cover the plan's top: tap its name to fold it to one line ("Desk · 3 things") and back; a tap on other
 * furniture shows that one. Above 1100 px it's a column beside the plan that stays in view. Not a modal: the
 * plan stays usable. Focus goes to its heading when it opens and back where it was when it closes; Esc,
 * × and Back close it. */
export function PlaceSheet({ id, name, count, onOpen, onClose }: {
  id: string; name: string; count: number | null; onOpen: (id: string) => void; onClose: () => void;
}) {
  const wide = useMedia(WIDE);
  const [folded, setFolded] = useState(false);
  const head = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const bodyId = useId();
  const returnTo = useRef<Element | null>(null);

  useEffect(() => {
    returnTo.current = document.activeElement;
    return () => {
      const el = returnTo.current as HTMLElement | null;
      if (el?.isConnected && typeof el.focus === "function") el.focus({ preventScroll: true });
    };
  }, []);
  useEffect(() => {
    setFolded(false);
    head.current?.focus({ preventScroll: true });
  }, [id]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || document.querySelector("dialog[open]")) return;
      onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const isFolded = folded && !wide;
  const summary = count === null ? "" : count === 1 ? "1 thing" : `${count} things`;
  return (
    <aside className={isFolded ? "place-sheet folded" : "place-sheet"} aria-labelledby={titleId}>
      <header className="place-sheet-head">
        <button ref={head} type="button" className="place-sheet-toggle" aria-expanded={wide ? undefined : !isFolded}
          aria-controls={bodyId} onClick={() => !wide && setFolded((f) => !f)} tabIndex={0}>
          {!wide && <span className="sheet-grip" aria-hidden="true" />}
          <span id={titleId} className="place-sheet-title">{name}</span>
          {summary && <span className="muted small">· {summary}</span>}
          {!wide && <Icon name="chevron" size="sm" className={isFolded ? "flip" : undefined} />}
          {!wide && <span className="sr-only">{isFolded ? "Show it" : "Fold it away"}</span>}
        </button>
        <IconButton icon="close" className="place-sheet-close" label={`Close ${name}`} onClick={onClose} />
      </header>
      <div id={bodyId} className="place-sheet-body" hidden={isFolded}>
        <PlaceView key={id} id={id} onOpen={onOpen} compact hideTitle />
        <a className="small" href={`#/place/${encodeURIComponent(id)}`}>Open as a page →</a>
      </div>
    </aside>
  );
}
