import { useEffect, useRef, useState } from "react";
import type { Theme } from "../../lib/theme";
import { Button } from "../ui/Button";
import { Kbd } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { CATALOGUE, EVERYDAY } from "./nav";
import { SettingsPopover } from "./SettingsPopover";

/** Close a popup on Esc, on a click outside it, and when the page changes. */
export function useDismiss(open: boolean, close: () => void, root: React.RefObject<HTMLElement | null>, route: string) {
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => { closeRef.current(); }, [route]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        close();
        root.current?.querySelector<HTMLElement>("[aria-expanded]")?.focus();
      }
    };
    const onDown = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) close(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("pointerdown", onDown); };
  }, [open, close, root]);
}

export function TopBar({ active, route, onLog, onPalette, theme, onTheme, gitDetails, onGitDetails, onShortcuts, settingsOpen, setSettingsOpen, onBackup }: {
  active: string; route: string; onLog: () => void; onPalette: () => void;
  theme: Theme; onTheme: (t: Theme) => void; gitDetails: boolean; onGitDetails: (on: boolean) => void; onShortcuts: () => void;
  settingsOpen: boolean; setSettingsOpen: (open: boolean) => void; onBackup: () => void;
}) {
  const [moreOpen, setMoreOpen] = useState(false);
  const moreRef = useRef<HTMLDivElement>(null);
  useDismiss(moreOpen, () => setMoreOpen(false), moreRef, route);
  const inMore = CATALOGUE.some((n) => n.hash === active);

  return (
    <header className="topbar">
      <a className="brand" href="#/" aria-label="lastseen: Find">
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <path d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7z" fill="var(--pin)" />
          <circle cx="12" cy="9" r="2.6" fill="var(--surface)" />
        </svg>
        <span>lastseen</span>
      </a>
      <nav className="nav" aria-label="Main">
        {EVERYDAY.map((n) => (
          <a key={n.hash} href={n.hash} aria-current={active === n.hash ? "page" : undefined}>{n.label}</a>
        ))}
        <div className="nav-more" ref={moreRef}>
          <button type="button" className={inMore ? "active" : undefined} aria-expanded={moreOpen} aria-controls="nav-more-menu"
            onClick={() => setMoreOpen((o) => !o)}>
            {inMore ? CATALOGUE.find((n) => n.hash === active)?.label : "More"} <Icon name="chevron" size="sm" />
          </button>
          {moreOpen && (
            <div className="menu" id="nav-more-menu">
              {CATALOGUE.map((n) => (
                <a key={n.hash} href={n.hash} aria-current={active === n.hash ? "page" : undefined}
                  onClick={() => setMoreOpen(false)}>
                  <span className="row"><Icon name={n.icon} size="sm" />{n.label}</span>
                  {n.hash === "#/items" && <Kbd keys={["G", "I"]} />}
                </a>
              ))}
            </div>
          )}
        </div>
      </nav>
      <div className="topbar-actions">
        <Button variant="ghost" icon="search" className="hide-touch" aria-label="Search, log or go anywhere (Ctrl or ⌘ K)"
          title="Search, log or go anywhere (Ctrl/⌘ K)" onClick={onPalette} />
        <Button variant="primary" icon="plus" className="log-btn" aria-label="Log where something is" title="Log where something is (L)"
          onClick={onLog}><span className="btn-label">Log a sighting</span></Button>
        <SettingsPopover open={settingsOpen} setOpen={setSettingsOpen} route={route} theme={theme} onTheme={onTheme}
          gitDetails={gitDetails} onGitDetails={onGitDetails} onShortcuts={onShortcuts} onBackup={onBackup} />
      </div>
    </header>
  );
}
