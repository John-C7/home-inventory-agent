import { useEffect, useId, useState } from "react";
import { api, onAPhone, useApi } from "../api";
import { useApp } from "../app-context";
import { Async, Button, ConfirmDialog, Icon, PromptDialog, Skeleton } from "../components/ui";
import { labelCode } from "../lib/labels";
import { hosted } from "../lib/host";
import { isInstalled, useInstall } from "../lib/pwa";
import { useTitle } from "../lib/route";
import { copyToClipboard } from "../lib/settings";

interface Device { id: string; name: string; paired_at: string; last_used: string }
interface Phones { devices: Device[]; address: string | null; reach: "ok" | "loopback" | "not_allowed" | null }
interface Code { code: string; link: string | null; expires_in: number }

/** Your phone (spec 054): from nothing to an icon on its home screen, and which phones may come in. */
export function PhonePage() {
  useTitle("Your phone");
  return (
    <div className="page phone-page">
      <header className="page-head"><h1>Your phone</h1></header>
      {hosted ? <ForTheApp /> : onAPhone() ? <OnThePhone /> : <OnTheComputer />}
    </div>
  );
}

function OnThePhone() {
  const install = useInstall();
  return (
    <section className="panel" aria-labelledby="phone-on">
      <h2 className="panel-title" id="phone-on">This phone is paired</h2>
      <p>It talks to lastseen on your computer over your own network, so the computer has to be on.</p>
      {isInstalled() ? <p className="muted">You're using the installed app.</p>
        : install ? <Button variant="primary" icon="download" onClick={() => void install()}>Install lastseen</Button>
          : <p>To put it on your home screen, open Chrome's <b>⋮</b> menu and tap <b>Add to Home screen</b>, then <b>Install</b>.</p>}
      <p className="muted small">Phones are added and removed on the computer, on this same page.</p>
    </section>
  );
}

function OnTheComputer() {
  const q = useApi<Phones>("/api/devices");
  const [code, setCode] = useState<Code | null>(null);
  return (
    <Async q={q} skeleton={<Skeleton variant="page" label="Looking up your phones" />}>{(p) => (
      <div className="phone-cols">
        <Steps phones={p} code={code} setCode={setCode} reload={q.reload} />
        <Paired devices={p.devices} reload={q.reload} watching={!!code} onNew={() => setCode(null)} />
      </div>
    )}</Async>
  );
}

/** On a server (spec 065) a browser signs in, so a code is only for the phone app. */
function ForTheApp() {
  const q = useApi<Phones>("/api/devices"), { fail } = useApp();
  const [code, setCode] = useState<Code | null>(null), [busy, setBusy] = useState(false);
  async function show() {
    setBusy(true);
    try { setCode(await api.post<Code>("/api/devices/code")); } catch (e) { fail(e); } finally { setBusy(false); }
  }
  return (
    <Async q={q} skeleton={<Skeleton variant="page" label="Looking up your phones" />}>{(p) => (
      <div className="phone-cols">
        <section className="panel" aria-labelledby="phone-app">
          <h2 className="panel-title" id="phone-app">Use the phone app with this home</h2>
          <p>The app keeps its own copy, so it also works without the internet. In it, tap <b>I use lastseen on a computer</b>, then scan this code.</p>
          {code ? <CodeCard code={code} onEnd={() => setCode(null)} />
            : <div className="phone-show"><Button variant="primary" icon="phone" busy={busy} onClick={() => void show()}>Show a code</Button></div>}
          <p className="muted small">In a phone's browser, open {p.address} and sign in as you did here.</p>
        </section>
        <Paired devices={p.devices} reload={q.reload} watching={!!code} onNew={() => setCode(null)} />
      </div>
    )}</Async>
  );
}

const windows = () => /win/i.test(navigator.platform);

function Steps({ phones, code, setCode, reload }: { phones: Phones; code: Code | null; setCode: (c: Code | null) => void; reload: () => void }) {
  const { fail } = useApp();
  const [busy, setBusy] = useState(false);
  const port = location.port && location.port !== "5173" ? location.port : "8000";
  const start = windows() ? `$env:LASTSEEN_ALLOWED_HOSTS="*.ts.net"; ./dev.ps1 api` : `LASTSEEN_ALLOWED_HOSTS="*.ts.net" make api`;
  async function show() {
    setBusy(true);
    try { setCode(await api.post<Code>("/api/devices/code")); } catch (e) { fail(e); } finally { setBusy(false); }
  }
  return (
    <section className="panel" aria-labelledby="phone-steps">
      <h2 className="panel-title" id="phone-steps">Put lastseen on your phone</h2>
      <ol className="steps">
        <li><b>Install Tailscale</b> on this computer and on the phone, and sign in to the same account on both. It's a private network between
          your own devices.</li>
        <li><b>Start lastseen</b> so that it answers to its Tailscale name.<Command text={start} /></li>
        <li><b>Share it with your own devices.</b> Once is enough. It prints the address your phone opens.<Command text={`tailscale serve --bg http://127.0.0.1:${port}`} /></li>
        <li><b>Give that address here.</b> <Address phones={phones} onSaved={() => { setCode(null); reload(); }} /></li>
        <li><b>Pair the phone.</b> Point its camera at the code and open the link.
          {code ? <CodeCard code={code} onEnd={() => setCode(null)} /> : (
            <div className="phone-show"><Button variant="primary" icon="phone" busy={busy} disabled={phones.reach !== "ok"} onClick={() => void show()}
              hint={!phones.address ? "Give the address first" : "This address can't reach lastseen yet"}>Show a code</Button></div>
          )}
        </li>
        <li><b>Add it to the home screen.</b> On the phone, open Chrome's <b>⋮</b> menu, tap <b>Add to Home screen</b>, then <b>Install</b>.</li>
      </ol>
      <p className="muted small">Do this before you print QR labels: they hold the same address.</p>
    </section>
  );
}

function Command({ text }: { text: string }) {
  const { toast, fail } = useApp();
  return (
    <div className="command">
      <code className="command-text card-well">{text}</code>
      <Button size="sm" icon="copy" onClick={() => void copyToClipboard(text, "This browser won't copy from here. Select the command instead.")
        .then(() => toast("Copied the command"), fail)}>Copy</Button>
    </div>
  );
}

function Address({ phones, onSaved }: { phones: Phones; onSaved: () => void }) {
  const { fail } = useApp();
  const id = useId();
  const [value, setValue] = useState(phones.address ?? "");
  const [busy, setBusy] = useState(false);
  const said = phones.reach === "ok" ? "" : phones.reach === "loopback" ? "Only this computer can open that address."
    : phones.reach === "not_allowed" ? "lastseen turns that name away. Start it with the command in step 2." : "";
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try { await api.put("/api/labels/base", { base: value }); onSaved(); } catch (err) { fail(err); } finally { setBusy(false); }
  }
  return (
    <form className="phone-address" onSubmit={(e) => void save(e)}>
      <label className="sr-only" htmlFor={id}>The address your phone opens</label>
      <input id={id} className="input" type="url" placeholder="https://my-computer.tail1234.ts.net" value={value} onChange={(e) => setValue(e.target.value)} />
      <Button type="submit" size="sm" busy={busy} disabled={!value.trim() || value === phones.address}>Save</Button>
      {phones.reach === "ok" && value === phones.address && <span className="phone-ok small"><Icon name="check" size="sm" />Ready</span>}
      {said && <p className="small label-warning" role="status">{said}</p>}
    </form>
  );
}

function CodeCard({ code, onEnd }: { code: Code; onEnd: () => void }) {
  const [left, setLeft] = useState(code.expires_in);
  useEffect(() => {
    const end = Date.now() + code.expires_in * 1000;
    const t = window.setInterval(() => {
      const s = Math.round((end - Date.now()) / 1000);
      if (s <= 0) onEnd(); else setLeft(s);
    }, 1000);
    return () => window.clearInterval(t);
  }, [code, onEnd]);
  const drawn = code.link ? labelCode(code.link) : null;
  return (
    <div className="phone-code">
      {drawn && <svg viewBox={`-4 -4 ${drawn.box} ${drawn.box}`} shapeRendering="crispEdges" role="img" aria-label="QR code that opens lastseen on your phone"><path d={drawn.d} /></svg>}
      <div>
        <p className="phone-code-text">{code.code}</p>
        <p className="muted small">Works once, for {left > 60 ? `${Math.ceil(left / 60)} more minutes` : `${left} more seconds`}. Type it in if the camera won't read it.</p>
        <Button size="sm" variant="ghost" onClick={onEnd}>Hide</Button>
      </div>
    </div>
  );
}

function Paired({ devices, reload, watching, onNew }: { devices: Device[]; reload: () => void; watching: boolean; onNew: () => void }) {
  const { toast, fail } = useApp();
  const [removing, setRemoving] = useState<Device | null>(null);
  const [renaming, setRenaming] = useState<Device | null>(null);
  // While a code is showing, look every 2 s for the phone that used it.
  const newest = devices[devices.length - 1]?.id;
  const [seen, setSeen] = useState(newest);
  useEffect(() => {
    if (!watching) { setSeen(newest); return; }
    if (newest && newest !== seen) { toast(`${devices[devices.length - 1].name} is paired`); setSeen(newest); onNew(); return; }
    const t = window.setInterval(reload, 2000);
    return () => window.clearInterval(t);
  }, [watching, newest, seen, devices, reload, toast, onNew]);
  return (
    <section className="panel" aria-labelledby="phone-list">
      <h2 className="panel-title" id="phone-list">Paired phones</h2>
      {devices.length === 0 ? <p className="muted">None yet. No other device can see your things.</p> : (
        <ul className="phone-list">{devices.map((d) => (
          <li key={d.id}>
            <Icon name="phone" />
            <span><b>{d.name}</b><span className="muted small">Paired {d.paired_at}, last used {d.last_used}</span></span>
            <Button size="sm" variant="ghost" onClick={() => setRenaming(d)} aria-label={`Rename ${d.name}`}>Rename</Button>
            <Button size="sm" variant="ghost" onClick={() => setRemoving(d)} aria-label={`Remove ${d.name}`}>Remove</Button>
          </li>))}
        </ul>
      )}
      {devices.length > 0 && <p className="muted small">Changes from a phone are signed with its name in History.</p>}
      <PromptDialog open={!!renaming} title="Rename this phone" label="Name" confirmLabel="Rename" maxLength={40} defaultValue={renaming?.name}
        lead="Its next changes are signed with this name." onClose={() => setRenaming(null)}
        onConfirm={async (name) => {
          try { await api.patch(`/api/devices/${renaming!.id}`, { name }); reload(); } catch (e) { fail(e); throw e; }
        }} />
      <ConfirmDialog open={!!removing} title={`Remove ${removing?.name ?? ""}?`} confirmLabel="Remove" danger body="It loses access at once. You can pair it again later." onClose={() => setRemoving(null)}
        onConfirm={async () => {
          try { await api.del(`/api/devices/${removing!.id}`); toast(`${removing!.name} can't open lastseen any more`); setRemoving(null); reload(); } catch (e) { fail(e); }
        }} />
    </section>
  );
}
