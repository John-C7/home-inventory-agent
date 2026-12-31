import * as SecureStore from "expo-secure-store";
import { openDatabaseAsync, type SQLiteDatabase } from "expo-sqlite";
import kv from "expo-sqlite/kv-store";
import type { Secrets, Store } from "../core/phone";
import { fromFirstVersion } from "../core/rows";

/** The home and the outbox: small rows in SQLite on the phone (ADR-0036). */
let opening: Promise<SQLiteDatabase> | null = null;
const open = () => opening ??= (async () => {
  const db = await openDatabaseAsync("lastseen.db");
  await db.execAsync("PRAGMA journal_mode = WAL; PRAGMA synchronous = FULL; CREATE TABLE IF NOT EXISTS kept (k TEXT PRIMARY KEY NOT NULL, v TEXT NOT NULL) WITHOUT ROWID;");
  return db;
})().catch((e: unknown) => { opening = null; throw e; });

const FIRST = ["copy", "outbox", "synced"] as const;
const forgetFirst = async () => { for (const k of FIRST) if (await kv.getItemAsync(k) !== null) await kv.removeItemAsync(k); };

export const store: Store = {
  async all() {
    const db = await open(), rows = await db.getAllAsync<{ k: string; v: string }>("SELECT k, v FROM kept");
    if (rows.length) { await forgetFirst(); return Object.fromEntries(rows.map((r) => [r.k, r.v])); }
    // The first version of the app kept three large values. They're taken over once.
    const [copy, outbox, synced] = await Promise.all(FIRST.map((k) => kv.getItemAsync(k))), old = fromFirstVersion(copy ?? null, outbox ?? null, synced ?? null);
    if (Object.keys(old).length) await store.write(old);
    await forgetFirst();                                     // only now: until here they're the only ones
    return old;
  },
  async write(changes) {
    const db = await open();
    await db.withExclusiveTransactionAsync(async (tx) => {
      for (const [k, v] of Object.entries(changes)) {
        if (v === null) await tx.runAsync("DELETE FROM kept WHERE k = ?", k);
        else await tx.runAsync("INSERT INTO kept (k, v) VALUES (?, ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v", k, v);
      }
    });
  },
};

/** The key: Android's Keystore or the iPhone's Keychain. Never in a backup of the phone to another phone. */
const only = { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY };
export const secrets: Secrets = {
  get: (k) => SecureStore.getItemAsync(k, only),
  set: (k, v) => SecureStore.setItemAsync(k, v, only),
  remove: (k) => SecureStore.deleteItemAsync(k, only),
};
