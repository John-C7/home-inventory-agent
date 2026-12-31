import type { Files } from "../core/pictures";

/** Only for looking at the app in a browser: pictures live as long as the page. */
const blobs = new Map<string, { blob: Blob; url: string }>();
const put = (k: string, blob: Blob) => { blobs.set(k, { blob, url: URL.createObjectURL(blob) }); };
export const files: Files = {
  async take(uri) { const name = `${Date.now()}.jpg`; put(name, await (await fetch(uri)).blob()); return name; },
  part: async (name) => blobs.get(name)?.blob ?? null,
  kept: async () => [],
  drop: async (name) => { blobs.delete(name); },
  seen: async () => [],
  async fetch(sha, url, headers) { const r = await fetch(url, { headers }); if (r.ok) put(sha, await r.blob()); return r.ok; },
  forget: async (shas) => shas.forEach((s) => blobs.delete(s)),
  uri: (_, name) => blobs.get(name)?.url ?? "",
  clear: async () => blobs.clear(),
};
