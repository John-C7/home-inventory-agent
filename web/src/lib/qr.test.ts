import { describe, expect, it } from "vitest";
import { alignment, capacity, errorBytes, formatBits, frame, MASKS, path, qr, qrPath, totalBytes, versionBits, type EcLevel, type Qr } from "./qr";

/** Reads a code back the way a phone does once it has straightened the picture: format, mask, path, blocks, bits.
 * It shares only the frame, the masks and the path with the encoder; error bytes are checked by dividing again. */
function read(code: Qr): string {
  const n = code.size, version = (n - 17) / 4, d = code.dark;
  let fmt = 0;
  const spots: [number, number][] = [[0, 8], [1, 8], [2, 8], [3, 8], [4, 8], [5, 8], [7, 8], [8, 8], [8, 7], [8, 5], [8, 4], [8, 3], [8, 2], [8, 1], [8, 0]];
  spots.forEach(([r, c], i) => { if (d[r][c]) fmt |= 1 << i; });
  let fmt2 = 0;
  for (let i = 0; i < 8; i++) if (d[8][n - 1 - i]) fmt2 |= 1 << i;
  for (let i = 8; i < 15; i++) if (d[n - 15 + i][8]) fmt2 |= 1 << i;
  expect(fmt2).toBe(fmt);
  const levels: EcLevel[] = ["L", "M", "Q", "H"];
  const [level, mask] = levels.flatMap((l) => MASKS.map((_, m) => [l, m] as const)).find(([l, m]) => formatBits(l, m) === fmt)!;
  const bits = path(frame(version).fixed).map(([r, c]) => (d[r][c] !== MASKS[mask](r, c) ? 1 : 0));
  const bytes = Array.from({ length: totalBytes(version) }, (_, i) => bits.slice(i * 8, i * 8 + 8).reduce((v: number, b) => v * 2 + b, 0));
  // the published block structure for the versions used here: [blocks, data bytes] twice, then error bytes
  const [n1, k1, n2, k2, ec] = STRUCTURE[`${version}${level}`];
  const lens = [...new Array<number>(n1).fill(k1), ...new Array<number>(n2).fill(k2)];
  const blocks: number[][] = lens.map(() => []);
  let at = 0;
  for (let i = 0; i < Math.max(...lens); i++) lens.forEach((len, b) => { if (i < len) blocks[b].push(bytes[at++]); });
  const checks: number[][] = lens.map(() => []);
  for (let i = 0; i < ec; i++) checks.forEach((c) => c.push(bytes[at++]));
  expect(at).toBe(bytes.length);
  blocks.forEach((b, i) => expect(errorBytes([...b, ...checks[i]], ec).every((x) => x === 0)).toBe(true));
  const flat = blocks.flat().flatMap((b) => Array.from({ length: 8 }, (_, i) => (b >> (7 - i)) & 1));
  const take = (from: number, len: number) => flat.slice(from, from + len).reduce((v: number, b) => v * 2 + b, 0);
  expect(take(0, 4)).toBe(4);
  const wide = version < 10 ? 8 : 16, len = take(4, wide);
  return new TextDecoder().decode(Uint8Array.from({ length: len }, (_, i) => take(4 + wide + i * 8, 8)));
}
const STRUCTURE: Record<string, [number, number, number, number, number]> = {
  "1M": [1, 16, 0, 0, 10], "2M": [1, 28, 0, 0, 16], "3M": [1, 44, 0, 0, 26], "4M": [2, 32, 0, 0, 18], "5M": [2, 43, 0, 0, 24],
  "6M": [4, 27, 0, 0, 16], "7M": [4, 31, 0, 0, 18], "8M": [2, 38, 2, 39, 22], "9M": [3, 36, 2, 37, 22], "10M": [4, 43, 1, 44, 26],
  "5Q": [2, 15, 2, 16, 18], "5H": [2, 11, 2, 12, 22], "3L": [1, 55, 0, 0, 15],
};

const STANDARD = "SC-037-01", READS = "SC-037-02";

describe(`QR codes from the standard (${STANDARD})`, () => {
  it("has the published error bytes, format, version and alignment values", () => {
    expect(errorBytes([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17], 10))
      .toEqual([196, 35, 39, 119, 235, 215, 231, 226, 93, 23]);
    expect(formatBits("M", 5).toString(2).padStart(15, "0")).toBe("100000011001110");
    expect(formatBits("L", 4).toString(2).padStart(15, "0")).toBe("110011000101111");
    expect(versionBits(7).toString(2).padStart(18, "0")).toBe("000111110010010100");
    expect([1, 2, 6, 7, 10].map(alignment)).toEqual([[], [6, 18], [6, 34], [6, 22, 38], [6, 28, 50]]);
    expect([1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(totalBytes)).toEqual([26, 44, 70, 100, 134, 172, 196, 242, 292, 346]);
    expect([1, 2, 5, 9, 10].map((v) => capacity("M", v))).toEqual([14, 26, 84, 180, 213]);
  });
});

describe(`a code reads back as what went in (${READS})`, () => {
  it("at every size, with every mask, and in any alphabet", () => {
    for (const len of [1, 14, 15, 26, 42, 62, 84, 106, 122, 152, 180, 181, 213]) {
      const text = "https://home.example/#/places/".padEnd(len, "abcdefghij0123456789").slice(0, len);
      expect(read(qr(text))).toBe(text);
    }
    for (let mask = 0; mask < 8; mask++) expect(read(qr("https://mac.tail1.ts.net/#/item/abc", "M", mask))).toBe("https://mac.tail1.ts.net/#/item/abc");
    expect(read(qr("Żółta kurtka, புத்தகம் 📦"))).toBe("Żółta kurtka, புத்தகம் 📦");
    expect(read(qr("a".repeat(60), "Q"))).toBe("a".repeat(60));
    expect(read(qr("b".repeat(44), "H"))).toBe("b".repeat(44));
    expect(read(qr("c".repeat(50), "L"))).toBe("c".repeat(50));
  });
  it("says so when the text doesn't fit", () => {
    expect(() => qr("x".repeat(214))).toThrow(/Too long/);
  });
  it("draws exactly the dark modules", () => {
    const code = qr("hello");
    const seen = code.dark.map((r) => r.map(() => false));
    for (const [, x, y, w] of qrPath(code).matchAll(/M(\d+) (\d+)h(\d+)v1h-\d+z/g)) for (let i = 0; i < +w; i++) seen[+y][+x + i] = true;
    expect(seen).toEqual(code.dark);
  });
});
