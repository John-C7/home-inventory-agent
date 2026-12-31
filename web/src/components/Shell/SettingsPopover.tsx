import { useRef } from "react";
import { readActor } from "../../api";
import { hosted } from "../../lib/host";
import type { Theme } from "../../lib/theme";
import { Button } from "../ui/Button";
import { Pill } from "../ui/Chip";
import { Segmented } from "../ui/Tabs";
import { useDismiss } from "./TopBar";

const THEMES: { id: Theme; label: string }[] = [{ id: "system", label: "System" }, { id: "light", label: "Light" }, { id: "dark", label: "Dark" }];

/** The gear: theme and "Show git details", both remembered in this browser (lib/theme.ts), and Back up… (spec 035). */
export function SettingsPopover({ open, setOpen, route, theme, onTheme, gitDetails, onGitDetails, onShortcuts, onBackup }: {
  open: boolean; setOpen: (open: boolean) => void; route: string; theme: Theme; onTheme: (t: Theme) => void;
  gitDetails: boolean; onGitDetails: (on: boolean) => void; onShortcuts: () => void; onBackup: () => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const actor = open ? readActor() : "";
  useDismiss(open, () => setOpen(false), root, route);
  return (
    <div className="anchor" ref={root}>
      <Button variant="ghost" icon="gear" aria-label="Settings" title="Settings" aria-expanded={open} aria-controls="settings-popover"
        onClick={() => setOpen(!open)} />
      {open && (
        <section className="popover" id="settings-popover" aria-label="Settings">
          <h2>Settings</h2>
          <div className="field">
            <span id="theme-label">Theme</span>
            <Segmented label="Theme" options={THEMES} value={theme} onChange={onTheme} block />
          </div>
          <label className="check">
            <input type="checkbox" checked={gitDetails} onChange={(e) => onGitDetails(e.target.checked)} />
            <span>Show git details <span className="muted">(commit and blob ids)</span></span>
          </label>
          <p className="small muted">Saved in this browser only.</p>
          {!hosted && <div className="popover-actor">
            {actor ? (
              <>
                <Pill tone="ok">By: {actor}</Pill>
                <a className="small" href="#/settings" onClick={() => setOpen(false)}>Change</a>
              </>
            ) : (
              <span className="small muted">
                No actor set · <a href="#/settings" onClick={() => setOpen(false)}>Set in Settings</a>
              </span>
            )}
          </div>}
          <div className="popover-actions">
            <a className="btn btn-quiet btn-small" href="#/settings" onClick={() => setOpen(false)}>{hosted ? "Account…" : "Data & settings…"}</a>
            {!hosted && <Button variant="quiet" size="sm" icon="box" onClick={() => { setOpen(false); onBackup(); }}>Back up…</Button>}
            <Button variant="quiet" size="sm" icon="keyboard" className="hide-touch" onClick={() => { setOpen(false); onShortcuts(); }}>
              Keyboard shortcuts
            </Button>
          </div>
        </section>
      )}
    </div>
  );
}
