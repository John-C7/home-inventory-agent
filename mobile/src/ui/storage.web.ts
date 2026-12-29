import type { Store } from "../core/phone";

/** Only for looking at the app in a browser while working on it. The app itself is for phones: see storage.ts. */
export const store: Store = {
  get: async (k) => localStorage.getItem(k),
  set: async (k, v) => localStorage.setItem(k, v),
  remove: async (k) => localStorage.removeItem(k),
};
export const secrets = store;
