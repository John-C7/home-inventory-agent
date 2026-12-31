/** This page came from a server that looks after several homes (spec 065): there are people who sign in, and nobody here can touch its files.
 *  The server says so in the page itself, so it's known before anything is asked. */
export const hosted = typeof document !== "undefined" && !!document.querySelector?.('meta[name="lastseen-hosted"]');

/** The invitation in the link that was sent to you: `#/join/<code>`. */
export const inviteFrom = (hash: string): string => /^#\/join\/([\w-]{10,60})$/.exec(hash)?.[1] ?? "";

const LOOPBACK = /^(localhost|127(\.\d+){3}|\[::1\])$/;
/** The address this page was opened at, when another device could open it too. */
export const ownBase = (origin: string): string | null => {
  try { return LOOPBACK.test(new URL(origin).hostname) ? null : origin; } catch { return null; }
};
