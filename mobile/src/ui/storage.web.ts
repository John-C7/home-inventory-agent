import type { Secrets, Store } from "../core/phone";

/** Only for looking at the app in a browser while working on it. The app itself is for phones: see storage.ts. */
const KEY = "computer";
export const store: Store = {
  all: async () => Object.fromEntries(Object.entries({ ...localStorage }).filter(([k]) => !k.startsWith(KEY))),
  write: async (changes) => { for (const [k, v] of Object.entries(changes)) if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); },
};
export const secrets: Secrets = {
  get: async (k) => localStorage.getItem(k),
  set: async (k, v) => localStorage.setItem(k, v),
  remove: async (k) => localStorage.removeItem(k),
};
