import kv from "expo-sqlite/kv-store";
import * as SecureStore from "expo-secure-store";
import type { Store } from "../core/phone";

/** The copy and the outbox: SQLite on the phone. */
export const store: Store = {
  get: (k) => kv.getItemAsync(k),
  set: (k, v) => kv.setItemAsync(k, v),
  remove: async (k) => { await kv.removeItemAsync(k); },
};

/** The key: Android's Keystore or the iPhone's Keychain. Never in a backup of the phone to another phone. */
const only = { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY };
export const secrets: Store = {
  get: (k) => SecureStore.getItemAsync(k, only),
  set: (k, v) => SecureStore.setItemAsync(k, v, only),
  remove: (k) => SecureStore.deleteItemAsync(k, only),
};
