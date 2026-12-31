/** Colours by their names, to draw a thing in its own (specs 053, 062). The phone app has a copy of this file and of the two with
 *  drawings, in `mobile/src/art`: a test keeps them the same. */

/** The same words and colours as `backend/lastseen/closet.py` (SC-053-14 keeps them alike). */
export const COLOURS: Record<string, string> = {
  white: "#f4f4f2", cream: "#efe6d2", beige: "#d9c7a7", khaki: "#a99a6c", brown: "#6e4a2f", black: "#1c1c1e", charcoal: "#3b3f45",
  grey: "#8a8f98", "light grey": "#c6c9cd", navy: "#1f2d4d", blue: "#3563a8", "light blue": "#9cc0e8", teal: "#1f7a78", green: "#3f7d4e",
  olive: "#6b6b3a", yellow: "#e3bf3c", gold: "#c9a54b", orange: "#d9772b", red: "#b8332f", maroon: "#6d2230", pink: "#e29db2",
  purple: "#6f4c94", lilac: "#b9a5d6",
};
const ALIASES: Record<string, string> = { gray: "grey", "light gray": "light grey", burgundy: "maroon", silver: "light grey", tan: "beige", "dark blue": "navy", violet: "purple" };

/** The colour to draw a garment in, or null for a word that isn't in the table. */
export function colourHex(word: string | null | undefined): string | null {
  const w = (word ?? "").trim().toLowerCase();
  return COLOURS[ALIASES[w] ?? w] ?? null;
}
/** The colour a thing's own name says ("Navy hoodie"), for one that has no colour written down. */
export function colourIn(name: string): string | null {
  const said = ` ${name.toLowerCase().split(/[^a-z]+/).join(" ")} `;
  const word = [...Object.keys(COLOURS), ...Object.keys(ALIASES)].filter((w) => said.includes(` ${w} `)).sort((a, b) => b.length - a.length)[0];
  return word ? colourHex(word) : null;
}
/** Dark cloth gets light seams. */
export function isDark(hex: string): boolean {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
  return 0.299 * r + 0.587 * g + 0.114 * b < 110;
}
