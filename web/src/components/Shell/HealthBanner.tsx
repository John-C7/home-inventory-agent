import { useCallback, useEffect, useRef, useState } from "react";
import { hosted } from "../../lib/host";
import { api, onAPhone, UNREACHABLE_EVENT } from "../../api";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";

const EVERY_MS = 15_000;

/** Says when the API stops answering, checks again every 15 s (and on focus, on "online", and right after
 * a request failed to reach it), and goes away by itself once it's back. */
export function HealthBanner({ onBack }: { onBack: () => void }) {
  const [down, setDown] = useState(false);
  const [checking, setChecking] = useState(false);
  const downRef = useRef(false);

  const check = useCallback(async () => {
    setChecking(true);
    try {
      await api.get("/api/health");
      if (downRef.current) onBack();
      downRef.current = false;
      setDown(false);
    } catch {
      downRef.current = true;
      setDown(true);
    } finally {
      setChecking(false);
    }
  }, [onBack]);

  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; void check(); }
  }, [check]);
  useEffect(() => {
    const now = () => { void check(); };
    const onFail = () => { if (!downRef.current) void check(); };
    window.addEventListener(UNREACHABLE_EVENT, onFail);
    if (!down) return () => window.removeEventListener(UNREACHABLE_EVENT, onFail);
    window.addEventListener("online", now);
    window.addEventListener("focus", now);
    const t = window.setInterval(now, EVERY_MS);
    return () => {
      window.removeEventListener(UNREACHABLE_EVENT, onFail);
      window.removeEventListener("online", now);
      window.removeEventListener("focus", now);
      window.clearInterval(t);
    };
  }, [down, check]);

  if (!down) return null;
  return (
    <div className="banner" role="alert">
      <Icon name="alert" size="sm" />
      {hosted ? <span>Can't reach lastseen. This page checks again every 15 seconds.</span> : onAPhone() ? <span>Can't reach your computer. Check that it's on with lastseen running, and that Tailscale is connected here.</span>
        : <span>Can't reach the lastseen API. Start it with <code>make api</code>; this page checks again every 15 seconds.</span>}
      <Button size="sm" busy={checking} onClick={() => void check()}>Check now</Button>
    </div>
  );
}
