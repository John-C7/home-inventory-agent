import { useCallback, useRef, type PointerEvent as ReactPointerEvent } from "react";

/** Press and hold (spec 032: hold a routine chip to go without the sheet). A short press is an ordinary
 * click; a press held for `ms` calls `onLong` and swallows the click that follows. Moving the finger more
 * than a few pixels (a scroll) cancels it. Keyboard users get the click (Enter/Space), which is the safe way. */
export function useLongPress(onLong: () => void, ms = 550) {
  const timer = useRef<number | null>(null);
  const fired = useRef(false);
  const start = useRef<{ x: number; y: number } | null>(null);

  const clear = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    start.current = null;
  }, []);

  return {
    onPointerDown: (e: ReactPointerEvent) => {
      if (e.button !== 0) return;
      fired.current = false;
      start.current = { x: e.clientX, y: e.clientY };
      timer.current = window.setTimeout(() => {
        fired.current = true;
        timer.current = null;
        onLong();
      }, ms);
    },
    onPointerMove: (e: ReactPointerEvent) => {
      if (start.current && Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) > 8) clear();
    },
    onPointerUp: () => {
      clear();
      // Some browsers send no click after a long press: forget it soon, so the next tap (or Enter) isn't swallowed.
      if (fired.current) window.setTimeout(() => { fired.current = false; }, 400);
    },
    onPointerLeave: clear,
    onPointerCancel: clear,
    onContextMenu: (e: { preventDefault: () => void }) => { if (fired.current || timer.current !== null) e.preventDefault(); },
    /** true when this click ends a long press (don't open the sheet too) */
    consumed: () => {
      const was = fired.current;
      fired.current = false;
      return was;
    },
  };
}
