const LOOPBACK = /^(localhost|127(\.\d+){3}|\[::1\])$/;
/** The address this page was opened at, when another device could open it too. */
export const ownBase = (origin: string): string | null => {
  try { return LOOPBACK.test(new URL(origin).hostname) ? null : origin; } catch { return null; }
};
