import { useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { copyToClipboard } from "../lib/settings";
import { Async, Button, ConfirmDialog, Pill, Skeleton } from "./ui";

interface Person { id: string; name: string; owner: boolean; login?: string }
interface Account extends Person { login: string; address: string; people: Person[] }

/** On a hosted lastseen (spec 065): who you are here, who else lives in this home, and taking the home with you. */
export function AccountSection() {
  const { toast, fail } = useApp();
  const q = useApi<Account>("/api/account");
  const [link, setLink] = useState(""), [removing, setRemoving] = useState<Person | null>(null);
  const [old, setOld] = useState(""), [fresh, setFresh] = useState(""), [busy, setBusy] = useState("");
  const run = async (what: string, f: () => Promise<unknown>) => {
    setBusy(what);
    try { await f(); } catch (e) { fail(e); } finally { setBusy(""); }
  };
  return (
    <Async q={q} skeleton={<Skeleton variant="answer" count={2} label="Looking up your account" />}>{(me) => (<>
      <section className="panel" aria-labelledby="account-title">
        <h2 className="panel-title" id="account-title">Your account</h2>
        <p>You're <b>{me.name}</b>, and sign in as <b>{me.login}</b>.</p>
        <form className="form" onSubmit={(e) => {
          e.preventDefault();
          void run("password", async () => {
            await api.post("/api/account/password", { old, new: fresh });
            setOld(""); setFresh("");
            toast("You have a new password. Other browsers have to sign in again. Phones stay paired.");
          });
        }}>
          <input type="text" autoComplete="username" value={me.login} readOnly hidden />
          <label className="field"><span>Password now</span>
            <input className="input" type="password" autoComplete="current-password" required value={old} onChange={(e) => setOld(e.target.value)} /></label>
          <label className="field"><span>New password</span>
            <input className="input" type="password" autoComplete="new-password" required minLength={10} maxLength={200} value={fresh} onChange={(e) => setFresh(e.target.value)} /></label>
          <div className="row wrap">
            <Button type="submit" busy={busy === "password"}>Change the password</Button>
            <Button variant="ghost" busy={busy === "out"} onClick={() => void run("out", async () => { await api.post("/api/account/sign-out"); location.replace("/"); })}>Sign out</Button>
          </div>
        </form>
      </section>
      <section className="panel" aria-labelledby="people-title">
        <h2 className="panel-title" id="people-title">People in this home</h2>
        <ul className="phone-list">{me.people.map((p) => (
          <li key={p.id}>
            <span><b>{p.name}</b>{p.login && <span className="muted small">{p.login}</span>}</span>
            {p.owner ? <Pill>Owner</Pill> : me.owner && <Button size="sm" variant="ghost" aria-label={`Remove ${p.name}`} onClick={() => setRemoving(p)}>Remove</Button>}
          </li>))}
        </ul>
        {me.owner && (link ? (
          <div className="command">
            <code className="command-text card-well">{link}</code>
            <Button size="sm" icon="copy" onClick={() => void copyToClipboard(link, "This browser won't copy from here. Select the link instead.").then(() => toast("Copied the invitation"), fail)}>Copy</Button>
            <p className="small muted">It works once, for a week. Whoever opens it sees and changes everything in this home, so send it only to them.</p>
          </div>
        ) : <Button icon="plus" busy={busy === "invite"} onClick={() => void run("invite", async () => setLink((await api.post<{ link: string }>("/api/account/invites")).link))}>Invite someone</Button>)}
      </section>
      {me.owner && (
        <section className="panel" aria-labelledby="take-title">
          <h2 className="panel-title" id="take-title">Take your home with you</h2>
          <p>One file with every thing, photo and change. <code>make restore</code> puts it back on a computer of your own.</p>
          <a className="btn" href="/api/account/export" download>Download everything</a>
        </section>
      )}
      <ConfirmDialog open={!!removing} title={`Remove ${removing?.name ?? ""}?`} confirmLabel="Remove" danger onClose={() => setRemoving(null)}
        body="They and the phones they paired lose access at once. What they added stays."
        onConfirm={async () => {
          try { await api.del(`/api/account/people/${removing!.id}`); toast(`${removing!.name} can't open this home any more`); setRemoving(null); q.reload(); } catch (e) { fail(e); }
        }} />
    </>)}</Async>
  );
}
