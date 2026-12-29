import { useEffect, useState, type FormEvent } from "react";
import { api, onAPhone, useApi } from "../api";
import { useApp } from "../app-context";
import { when } from "../format";
import { copyToClipboard, isStillRunning } from "../lib/settings";
import { useGate } from "../lib/undo";
import type { BackupStatus, StillRunning } from "../types";
import { Async, Button, ConfirmDialog, Icon, Pill, PromptDialog, Skeleton } from "./ui";

const PATH = "/api/backup";

/** Settings › Nightly backup (spec 058): an encrypted copy of everything in a folder you choose, tested every week. */
export function NightlyBackupSection() {
  const { toast, fail } = useApp();
  const q = useApi<BackupStatus>(PATH, "all");
  const gate = useGate();
  const [place, setPlace] = useState("");
  const [newKey, setNewKey] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [confirmKey, setConfirmKey] = useState(false);
  const saved = q.data?.place;
  useEffect(() => { if (saved) setPlace(saved); }, [saved]);

  const { reload } = q;
  const firstOne = Boolean(q.data?.on && !q.data.last_ok_at && !q.data.problem);
  useEffect(() => {                                              // the first backup is on its way: show when it's there
    if (!firstOne) return;
    const t = window.setInterval(reload, 3000);
    return () => window.clearInterval(t);
  }, [firstOne, reload]);

  const setup = (fresh_key: boolean) => gate.run("setup", async () => {
    try {
      const r = await api.put<BackupStatus>(PATH, { place: place.trim(), fresh_key });
      if (r.recovery_key) setNewKey(r.recovery_key);
      toast("Nightly backup is on. The first one starts now.");
      q.reload();
    } catch (e) {
      fail(e);
    }
  });

  const run = (what: "run" | "test") => gate.run(what, async () => {
    try {
      const r = await api.post<{ missing: string[] | number } | StillRunning>(`${PATH}/${what}`);
      if (isStillRunning(r)) toast("Still working on it. It goes on by itself: see Background work.");
      else {
        const lost = typeof r.missing === "number" ? r.missing : r.missing.length;
        const but = lost ? ` Except ${lost} ${lost === 1 ? "photo that's" : "photos that are"} lost or damaged on this computer.` : "";
        toast((what === "run" ? "Backed up." : "It restores: everything was there.") + but);
      }
    } catch (e) {
      fail(e);
    }
    q.reload();
  });

  async function off() {
    try {
      await api.del(PATH);
      toast("Nightly backup is off. The backups you have stay where they are.");
      q.reload();
    } catch (e) {
      fail(e);
    }
  }

  async function checkKey(key: string) {
    try {
      await api.post(`${PATH}/check-key`, { key });
      toast("That's the right key. Keep it where it is.");
      q.reload();
    } catch (e) {
      fail(e);
      throw e;                                   // keeps the dialog open
    }
  }

  return (
    <section className="panel pack-panel" aria-labelledby="nightly-settings-title">
      <div className="panel-head">
        <h2 className="panel-title" id="nightly-settings-title">Nightly backup</h2>
        {q.data && <Pill tone={q.data.on ? "ok" : undefined}>{q.data.on ? "On" : "Off"}</Pill>}
      </div>
      <p className="small muted">
        Every night, an encrypted copy of your history, photos and reminder choices goes into a folder you choose: a USB drive, or a folder
        your cloud app syncs. Once a week lastseen restores the newest one to check it.
      </p>
      {newKey && (
        <div className="callout warn stack" role="alert">
          <b>Your recovery key. You see it only now.</b>
          <code className="mono command-text">{newKey}</code>
          <span>Without it nobody can open a backup, lastseen included. Keep it somewhere other than this computer, on paper or in a password manager.</span>
          <div className="row wrap">
            <Button size="sm" icon="copy" onClick={() => void copyToClipboard(newKey).then(() => toast("Copied."), (e: unknown) => fail(e))}>Copy</Button>
            <Button size="sm" variant="primary" onClick={() => setNewKey(null)}>I've put it somewhere safe</Button>
          </div>
        </div>
      )}
      <Async q={q} inline skeleton={<Skeleton variant="line" count={2} label="Reading the backup's state" />}>{(s) => (
        <div className="stack">
          {s.problem && <p className="callout warn small" role="alert">{s.problem}</p>}
          {s.on && (
            <p className="small muted">
              Last backup: {s.last_ok_at ? when(s.last_ok_at) : "none yet"} · Last test: {s.tested_at ? when(s.tested_at) : "none yet"} · In <code>{s.folder}</code>
            </p>
          )}
          {s.on && s.missing > 0 && (
            <p className="callout warn small">
              {s.missing} {s.missing === 1 ? "photo is" : "photos are"} lost or damaged on this computer, so the backup doesn't have {s.missing === 1 ? "it" : "them"}.
            </p>
          )}
          {s.on && s.same_disk && (
            <p className="small muted">That folder is on the same disk as lastseen. It's safe only if a cloud app copies it elsewhere.</p>
          )}
          {s.on && s.check_key && !newKey && (
            <p className="callout small">Can you still find your recovery key? Type it in once to be sure it's the right one.</p>
          )}
          <form className="form" onSubmit={(e: FormEvent) => { e.preventDefault(); void setup(false); }}>
            <label className="field">
              <span>Folder on this computer</span>
              <input className="input" value={place} required placeholder="E:\Backups or /media/usb" onChange={(e) => setPlace(e.target.value)} />
            </label>
            <div className="row wrap">
              <Button type="submit" size="sm" variant={s.on ? "secondary" : "primary"} busy={gate.busy("setup")}
                disabled={!place.trim() || (s.on && place.trim() === s.place)} hint="Choose another folder first">{s.on ? "Use this folder" : "Turn on"}</Button>
              {s.on && <>
                <Button size="sm" variant="primary" busy={gate.busy("run")} onClick={() => void run("run")}>Back up now</Button>
                <Button size="sm" busy={gate.busy("test")} onClick={() => void run("test")}>Test it now</Button>
                <Button size="sm" onClick={() => setChecking(true)}>Check my key</Button>
                <Button size="sm" onClick={() => setConfirmKey(true)}>I lost my key</Button>
                <Button size="sm" variant="ghost" onClick={() => void off()}>Turn off</Button>
              </>}
            </div>
          </form>
        </div>
      )}</Async>
      <PromptDialog open={checking} title="Check your recovery key" label="Recovery key" confirmLabel="Check" maxLength={120}
        placeholder="9 groups of 4" lead="Type the one you kept, not one copied from here." onConfirm={checkKey} onClose={() => setChecking(false)} />
      <ConfirmDialog open={confirmKey} title="Make a new recovery key?" confirmLabel="Make a new key"
        body={<p>lastseen starts a new backup with a new key, next to the old one. The old backups stay, and only the old key opens them.</p>}
        onConfirm={() => setup(true)} onClose={() => setConfirmKey(false)} />
    </section>
  );
}

/** On every page of this computer's dashboard: the backup needs you. A phone doesn't show it, because it can't do anything about it. */
export function BackupBanner() {
  const q = useApi<BackupStatus>(onAPhone() ? null : PATH);      // when the page opens and when you come back to it
  const { reload } = q;
  useEffect(() => {
    window.addEventListener("focus", reload);
    return () => window.removeEventListener("focus", reload);
  }, [reload]);
  if (!q.data?.problem) return null;
  return (
    <div className="banner" role="status">
      <Icon name="alert" size="sm" />
      <span>{q.data.problem}</span>
      <a className="btn btn-small" href="#/settings">Settings</a>
    </div>
  );
}
