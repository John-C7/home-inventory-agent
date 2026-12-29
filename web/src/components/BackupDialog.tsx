import { useState } from "react";
import { useApp } from "../app-context";
import { Button, Dialog } from "./ui";

const EXPORT = "make export";
const RESTORE = "make restore ARCHIVE=~/lastseen-YYYYMMDD.tar.gz INTO=~/lastseen-restored";

/** One command and a copy button. */
function Command({ text, label }: { text: string; label: string }) {
  const { toast } = useApp();
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      toast("Couldn't copy here: select the command and copy it yourself.", "error");
    }
  }
  return (
    <div className="command">
      <code className="mono command-text" aria-label={label}>{text}</code>
      <Button size="sm" icon={copied ? "check" : "copy"} onClick={copy} aria-label={`Copy: ${label}`}>{copied ? "Copied" : "Copy"}</Button>
    </div>
  );
}

/** Settings › Back up… (spec 035, ADR-0016). The browser never writes an archive: the backup is made and restored on
 * the computer lastseen runs on, from a terminal in the lastseen folder. */
export function BackupDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} title="Back up and restore" onClose={onClose}
      lead="A backup is one file you can keep on a USB stick or another disk. Make it on the computer lastseen runs on. For one that runs by itself, see Nightly backup in Settings.">
      <section className="backup-step">
        <h3>Make a backup</h3>
        <p className="small">In a terminal, in the lastseen folder:</p>
        <Command text={EXPORT} label="Make a backup" />
        <p className="small muted">It writes <code className="mono">~/lastseen-YYYYMMDD.tar.gz</code> and checks it before it finishes: the
          history in it is rebuilt and counted, so a backup that says it worked can be restored.</p>
      </section>
      <section className="backup-step">
        <h3>Restore it</h3>
        <Command text={RESTORE} label="Restore a backup" />
        <p className="small muted">Into a new or empty folder only. It checks every part of the file, and stops without leaving
          anything behind if one doesn't match. Then start lastseen with <code className="mono">LASTSEEN_DATA=~/lastseen-restored make api</code>.</p>
      </section>
      <section className="backup-step">
        <h3>What's in it</h3>
        <ul className="small backup-list">
          <li>Your whole history: every thing, place, sighting and change (the world repo).</li>
          <li>The photos something refers to.</li>
          <li>A spreadsheet of your things (<code className="mono">items.csv</code>).</li>
        </ul>
        <p className="small muted">Not in it: this browser's settings, Google imports, and photo maps (they're rebuilt from the
          photos). The file isn't encrypted and describes your home, so keep it private.</p>
      </section>
      <div className="form-actions">
        <a className="btn" href="/api/export/items.csv" download>Only the spreadsheet (CSV)</a>
        <Button variant="primary" onClick={onClose}>Done</Button>
      </div>
    </Dialog>
  );
}
