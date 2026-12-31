import { Directory, File, Paths } from "expo-file-system";
import type { Files } from "../core/pictures";

/** Pictures in the app's own folders. `taken` is with the documents, so the phone never clears it by itself; `seen` may go, and is fetched again. */
const taken = () => folder(new Directory(Paths.document, "taken")), seen = () => folder(new Directory(Paths.cache, "seen"));
function folder(d: Directory) {
  if (!d.exists) d.create({ intermediates: true, idempotent: true });
  return d;
}

export const files: Files = {
  async take(uri) {
    const from = new File(uri), name = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}${from.extension || ".jpg"}`;
    const to = new File(taken(), name);
    await from.move(to).catch(() => from.copy(to));          // the camera's own copy goes with it
    return name;
  },
  async part(name) {
    const f = new File(taken(), name);
    return f.exists ? f : null;                               // Expo's fetch reads a File itself
  },
  async kept() { return taken().list().flatMap((f) => (f instanceof File ? [f.name] : [])); },
  async drop(name) { const f = new File(taken(), name); if (f.exists) f.delete(); },
  async seen() { return seen().list().flatMap((f) => (f instanceof File && !f.name.includes(".") ? [f.name] : [])); },
  async fetch(sha, url, headers) {
    // Under another name first: half a picture must never look like a whole one.
    const part = new File(seen(), `${sha}.part`);
    await File.downloadFileAsync(url, part, { headers, idempotent: true });
    const whole = new File(seen(), sha);
    if (whole.exists) whole.delete();
    await part.move(whole);
    return true;
  },
  async forget(shas) { for (const s of shas) { const f = new File(seen(), s); if (f.exists) f.delete(); } },
  uri: (where, name) => new File(where === "taken" ? taken() : seen(), name).uri,
  async clear() { for (const d of [taken(), seen(), new Directory(Paths.cache, "ImagePicker")]) if (d.exists) d.delete(); },
};
