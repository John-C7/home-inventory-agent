import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import { inviteFrom } from "../lib/host";
import { useTitle } from "../lib/route";
import { Button } from "./ui";

/** All you see of a hosted lastseen until you're in (spec 065): your name and password, or the invitation you were sent. */
export function SignInScreen({ onIn }: { onIn: () => void }) {
  const [code, setCode] = useState(() => inviteFrom(location.hash));
  const [login, setLogin] = useState(""), [name, setName] = useState(""), [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const joining = !!code;
  useTitle(joining ? "Join" : "Sign in");
  useEffect(() => {                                          // an invitation opened while this is on the screen
    const link = () => { const c = inviteFrom(location.hash); if (c) { setCode(c); setError(""); } };
    window.addEventListener("hashchange", link);
    return () => window.removeEventListener("hashchange", link);
  }, []);

  async function go(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api.post(joining ? "/api/account/join" : "/api/account/sign-in", joining ? { code, login, name, password } : { login, password });
      onIn();
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <main className="pair-screen">
      <img src="/icons/icon-192.png" alt="" width={72} height={72} />
      <h1>{joining ? "Join lastseen" : "Sign in"}</h1>
      <p className="lead muted">{joining ? "Choose how you sign in from now on." : "Know where you last saw it."}</p>
      <form className="form" onSubmit={(e) => void go(e)}>
        {joining && <label className="field"><span>Your name</span>
          <input className="input" value={name} maxLength={40} required autoComplete="name" onChange={(e) => setName(e.target.value)} />
          <span className="field-hint">What you change is signed with it.</span></label>}
        <label className="field"><span>Sign-in name</span>
          <input className="input" value={login} maxLength={80} required autoComplete="username" autoCapitalize="none" spellCheck={false}
            onChange={(e) => setLogin(e.target.value)} /></label>
        <label className="field"><span>Password</span>
          <input className="input" type="password" value={password} maxLength={200} minLength={joining ? 10 : undefined} required
            autoComplete={joining ? "new-password" : "current-password"} onChange={(e) => setPassword(e.target.value)} />
          {joining && <span className="field-hint">At least 10 characters. A few words in a row are easy to remember.</span>}</label>
        {error && <p className="error" role="alert">{error}</p>}
        <Button type="submit" variant="primary" busy={busy}>{joining ? "Join" : "Sign in"}</Button>
      </form>
      {joining ? <p className="small muted">You have an account already? <a href="#/" onClick={() => { setCode(""); setError(""); }}>Sign in</a></p>
        : <p className="small muted">New here? Open the invitation you were sent. Forgot your password? Whoever runs this server can give you a new one.</p>}
    </main>
  );
}
