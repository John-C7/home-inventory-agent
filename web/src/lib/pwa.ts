/** The phone app (spec 054): the pairing code in a link, installing, and the worker that keeps the shell. */
import { useSyncExternalStore } from "react";
import { onAPhone } from "../api";

const CODE = /^[2-9A-HJKMNP-Z]{8}$/;

/** "k7qm 4txp", "K7QM-4TXP" → "K7QM-4TXP"; anything else → "". */
export function tidyCode(text: string): string {
  const c = text.toUpperCase().replace(/[^A-Z0-9]/g, "");
  return CODE.test(c) ? `${c.slice(0, 4)}-${c.slice(4)}` : "";
}

/** The code in `#/pair/K7QM-4TXP`. */
export function codeFrom(hash: string): string {
  const m = /^#\/pair\/([^/?]+)/.exec(hash);
  if (!m) return "";
  try { return tidyCode(decodeURIComponent(m[1])); } catch { return ""; }
}

interface InstallPrompt extends Event { prompt: () => Promise<unknown>; userChoice: Promise<{ outcome: "accepted" | "dismissed" }> }
let waiting: InstallPrompt | null = null;
const listeners = new Set<() => void>();
const set = (p: InstallPrompt | null) => { waiting = p; listeners.forEach((f) => f()); };
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };

/** Chrome's own install question, when it's ready to ask it; null before that, or once it's installed. */
export function useInstall(): (() => Promise<void>) | null {
  const p = useSyncExternalStore(subscribe, () => waiting);
  return p && (async () => { set(null); await p.prompt(); });
}

export const isInstalled = () => typeof matchMedia === "function" && matchMedia("(display-mode: standalone)").matches;

/** Only for a phone: on the computer a kept shell would only get in the way of `make build`. */
export function startPhoneApp(): void {
  if (!import.meta.env.PROD || !onAPhone()) return;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); set(e as InstallPrompt); });
  window.addEventListener("appinstalled", () => set(null));
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => undefined); });
  }
}
