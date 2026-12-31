import * as Crypto from "expo-crypto";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { AccessibilityInfo, AppState } from "react-native";
import { Phone, type State } from "../core/phone";
import type { Change } from "../core/types";
import { Pictures } from "../core/pictures";
import { files } from "./files";
import { secrets, store } from "./storage";

export const pictures = new Pictures(files);
export const phone = new Phone(store, secrets, () => Crypto.randomUUID(), undefined, undefined, files, pictures);
export const usePhone = (): State => useSyncExternalStore(phone.subscribe, phone.get, phone.get);

const EVERY_MS = 60_000, TOAST_MS = 8_000;

export interface Toast { text: string; undo?: () => void }
interface Ui {
  toast: Toast | null;
  say: (text: string, undo?: () => void) => void;
  /** Do it, say so, and offer to undo it. */
  act: (change: Change, said: string) => Promise<string | null>;
}
const Context = createContext<Ui>({ toast: null, say: () => undefined, act: async () => null });
export const useUi = () => useContext(Context);

export function PhoneProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    // The phone may not let its storage be read yet, just after it was started or while it's locked: then again on the next occasion.
    const wake = () => void phone.open().then(() => phone.sync(), () => undefined);
    wake();
    // On opening the app, on coming back to it, and every minute while it's on the screen.
    const back = AppState.addEventListener("change", (s) => { if (s === "active") wake(); });
    const tick = setInterval(() => { if (AppState.currentState === "active") wake(); }, EVERY_MS);
    return () => { back.remove(); clearInterval(tick); };
  }, []);

  const say = useCallback((text: string, undo?: () => void) => {
    clearTimeout(timer.current);
    setToast({ text, undo: undo && (() => { setToast(null); undo(); }) });
    AccessibilityInfo.announceForAccessibility(text);
    timer.current = setTimeout(() => setToast(null), TOAST_MS);
  }, []);

  const act = useCallback(async (change: Change, said: string) => {
    try {
      const id = await phone.do(change);
      say(said, change.kind === "undo" ? undefined : () => void phone.do({ kind: "undo", of: id }).then(() => say(phone.get().problem && !phone.get().local ? "Undone here. Your computer hears it later." : "Undone."), () => say("That couldn't be undone here.")));
      return id;
    } catch {
      say("It couldn't be written down on this phone. Is its storage full?");
      return null;
    }
  }, [say]);

  const ui = useMemo(() => ({ toast, say, act }), [toast, say, act]);
  return <Context.Provider value={ui}>{children}</Context.Provider>;
}
