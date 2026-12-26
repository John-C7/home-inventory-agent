import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import { useTitle } from "../lib/route";
import { codeFrom, tidyCode } from "../lib/pwa";
import { Button } from "./ui";

/** All a device sees until it's paired (spec 054). */
export function PairScreen({ onPaired }: { onPaired: () => void }) {
  useTitle("Pair this phone");
  const [code, setCode] = useState(() => codeFrom(location.hash));
  const [name, setName] = useState("My phone");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const good = tidyCode(code);
  useEffect(() => {                                          // a fresh code, scanned while this is already open
    const link = () => { const c = codeFrom(location.hash); if (c) { setCode(c); setError(""); } };
    window.addEventListener("hashchange", link);
    return () => window.removeEventListener("hashchange", link);
  }, []);

  async function pair(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !good) return;
    setBusy(true);
    setError("");
    try {
      await api.post("/api/devices/pair", { code: good, name });
      onPaired();
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <main className="pair-screen">
      <img src="/icons/icon-192.png" alt="" width={72} height={72} />
      <h1>Pair this phone</h1>
      <p className="lead muted">It then opens your lastseen without asking again. Everything stays on your computer.</p>
      <form className="form" onSubmit={(e) => void pair(e)}>
        <div className="field">
          <label htmlFor="pair-code">Code</label>
          <input id="pair-code" className="input pair-code" value={code} maxLength={12} autoComplete="off" autoCapitalize="characters" spellCheck={false}
            placeholder="K7QM-4TXP" aria-describedby="pair-where" onChange={(e) => { setCode(e.target.value.toUpperCase()); setError(""); }} />
          <p id="pair-where" className="field-hint">On your computer, open lastseen, then <b>More</b>, <b>Your phone</b>, <b>Show a code</b>.</p>
        </div>
        <label className="field"><span>Name of this phone</span>
          <input className="input" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <Button type="submit" variant="primary" busy={busy} disabled={!good}>Pair this phone</Button>
      </form>
    </main>
  );
}
