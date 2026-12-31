/** Shop-style pictures by way of your own AI app (spec 066): which picture is which thing, no React. */

export interface Change { what: "colour" | "print" | "shape"; say: string }
export interface Likely { id: string; name: string; distance: number; changes: Change[]; compared: boolean }
export interface StudioResult { file: string; photo: string; picture: string | null; hint: string | null; how: "name" | "place" | null; likely: Likely[]; drawn?: boolean; problem?: undefined }
export interface StudioFailure { file: string; problem: string }

/** The page with these already chosen. */
export const studioFor = (ids: string[]) => `#/studio?${ids.map((id) => `item=${encodeURIComponent(id)}`).join("&")}`;

/** Over this, a picture isn't like anything in the pack. */
export const STRANGER = 0.6;
const SURE = 0.3, LEAD = 0.06, SWAPPED = 0.2;

export interface Guess { id: string | null; sure: boolean }

/** Which thing each picture is of, looking at them all at once: a file name or a place on the sheet says so, unless the picture
 * plainly looks like another one; the rest go to the nearest look, each thing once before any gets a second picture. `held` are
 * things that already have a picture from an earlier upload. */
export function assign(results: Pick<StudioResult, "hint" | "likely">[], held: Iterable<string> = []): Guess[] {
  const out: (Guess | null)[] = results.map(() => null);
  const had = new Set(held), taken = new Set(had);
  results.forEach((r, i) => {
    const said = r.likely.find((l) => l.id === r.hint);
    if (!said) return;
    const best = r.likely.reduce((a, b) => (b.distance < a.distance ? b : a));
    if (said.compared && said.distance - best.distance > SWAPPED) return;             // the app mixed the names up
    out[i] = { id: said.id, sure: said.compared && said.distance <= STRANGER && !taken.has(said.id) };
    taken.add(said.id);
  });
  const pairs = results.flatMap((r, i) => (out[i] ? [] : r.likely.filter((l) => l.compared && l.distance <= STRANGER).map((l) => ({ i, id: l.id, d: l.distance }))))
    .sort((a, b) => a.d - b.d);
  for (const once of [true, false]) {
    for (const p of pairs) {
      if (out[p.i]) continue;
      if (had.has(p.id) && p.d <= SURE) { out[p.i] = { id: p.id, sure: false }; continue; }          // another try at one you have
      if (once && taken.has(p.id)) continue;
      // Sure means nothing else in the pack comes close, whether it has a picture or not.
      const others = results[p.i].likely.filter((l) => l.id !== p.id);
      out[p.i] = { id: p.id, sure: once && !results[p.i].hint && p.d <= SURE && others.every((l) => l.compared && l.distance - p.d >= LEAD) };
      taken.add(p.id);
    }
  }
  return out.map((g) => g ?? { id: null, sure: false });
}

/** Lists of at most `size`, in order. */
export function chunks<T>(list: T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < list.length; i += size) out.push(list.slice(i, i + size));
  return out;
}

/** What to say about a result, most telling first. Nothing measured isn't a promise, so the words never say "the same". */
export function remarks(guess: Guess, likely: Likely | undefined): string[] {
  if (!guess.id) return ["Choose which one this is."];
  if (!likely?.compared) return ["lastseen couldn't compare this one with your photo. Look closely."];
  const said = likely.changes.map((c) => c.say);
  if (!guess.sure) said.unshift("Not sure this is the right one.");
  return said;
}

/** The words that ask the same chat to have another go, from what lastseen measured. */
export function askAgain(name: string, changes: Change[]): string {
  const fix: Record<Change["what"], string> = {
    colour: "the colour changed: match the colour in my photo exactly",
    print: "the print, logo or second colour changed: copy it exactly from my photo",
    shape: "the shape changed: keep the sleeves, length, collar and fit of my photo",
  };
  const list = [...new Set(changes.map((c) => fix[c.what]))];
  return `Make the picture of the ${name} again from my original photo. ${list.length ? `In your version ${list.join("; ")}. ` : "Stay closer to my photo in every detail. "}Keep everything else as I asked, and give me one square picture.`;
}

/** The same for a drawing. Claude has the whole file in the chat, so it's asked for one square and not for all of them. */
export function redrawAgain(name: string, tag: string, changes: Change[]): string {
  const fix: Record<Change["what"], string> = {
    colour: "the colour is off: take it from my photo again",
    print: "the print, pattern or second colour is off: count it and draw it again from my photo",
    shape: "the outline is off: compare the sleeves, length, collar and width with my photo",
  };
  const list = [...new Set(changes.map((c) => fix[c.what]))];
  return `Look at my photo of the ${name} again and improve its drawing. ${list.length ? `In your version ${list.join("; ")}. ` : "Look for details that you left out or simplified. "}Keep the same style, size and id, and give me one plain SVG file with only that one in it, as <svg id="ls${tag}" viewBox="0 0 1000 1000">.`;
}
