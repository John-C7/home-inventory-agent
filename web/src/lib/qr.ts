/** QR codes with no library (spec 037, ADR-0024): byte mode, versions 1–10, the four error levels, all eight masks,
 * per ISO/IEC 18004. Pure: text in, a square of booleans out. */

export type EcLevel = "L" | "M" | "Q" | "H";
export interface Qr { size: number; version: number; mask: number; level: EcLevel; dark: boolean[][] }

export const MAX_VERSION = 10;
const LEVELS: Record<EcLevel, { bits: number; row: number }> = {
  L: { bits: 1, row: 0 }, M: { bits: 0, row: 1 }, Q: { bits: 3, row: 2 }, H: { bits: 2, row: 3 },
};
/** Error-correction bytes per block, and the number of blocks, by level (rows) and version 1–10 (columns). */
const EC_BYTES = [
  [7, 10, 15, 20, 26, 18, 20, 24, 30, 18],
  [10, 16, 26, 18, 24, 16, 18, 22, 22, 26],
  [13, 22, 18, 26, 18, 24, 18, 22, 20, 24],
  [17, 28, 22, 16, 22, 28, 26, 26, 24, 28],
];
const BLOCKS = [
  [1, 1, 1, 1, 1, 2, 2, 2, 2, 4],
  [1, 1, 1, 2, 2, 4, 4, 4, 5, 5],
  [1, 1, 2, 2, 4, 4, 6, 6, 8, 8],
  [1, 1, 2, 4, 4, 4, 5, 6, 8, 8],
];

// ── GF(256) with x^8 + x^4 + x^3 + x^2 + 1 ───────────────────────────────
const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
for (let i = 0, x = 1; i < 255; i++) {
  EXP[i] = EXP[i + 255] = x;
  LOG[x] = i;
  x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
}
const mul = (a: number, b: number) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

/** The Reed–Solomon bytes that go after `data`. */
export function errorBytes(data: number[], n: number): number[] {
  let gen = [1];
  for (let i = 0; i < n; i++) {
    const next = new Array<number>(gen.length + 1).fill(0);
    gen.forEach((g, j) => { next[j] ^= g; next[j + 1] ^= mul(g, EXP[i]); });
    gen = next;
  }
  const rest = [...data, ...new Array<number>(n).fill(0)];
  for (let i = 0; i < data.length; i++) {
    const f = rest[i];
    if (f) gen.forEach((g, j) => { rest[i + j] ^= mul(g, f); });
  }
  return rest.slice(data.length);
}

// ── capacity ─────────────────────────────────────────────────────────────
/** Centres of the alignment squares along one side. */
export function alignment(version: number): number[] {
  if (version === 1) return [];
  const last = version * 4 + 10, n = Math.floor(version / 7) + 2;
  const step = n === 2 ? 0 : Math.ceil((last - 6) / (n - 1) / 2) * 2;
  return [6, ...Array.from({ length: n - 1 }, (_, i) => last - step * (n - 2 - i))];
}

/** All the bytes a version holds, data and error correction together. */
export function totalBytes(version: number): number {
  const size = version * 4 + 17, a = alignment(version).length;
  let bits = size * size - 3 * 64 - 31 - 2 * (size - 16);            // finders with their gaps, format, timing
  if (a) bits -= (a * a - 3) * 25 - 2 * (a - 2) * 5;                 // squares on the timing lines share 5 modules
  if (version >= 7) bits -= 36;
  return bits >> 3;
}

const dataBytes = (version: number, level: EcLevel) =>
  totalBytes(version) - EC_BYTES[LEVELS[level].row][version - 1] * BLOCKS[LEVELS[level].row][version - 1];

const headerBits = (version: number) => 4 + (version < 10 ? 8 : 16);

/** The most bytes of text a code can hold at this level. */
export const capacity = (level: EcLevel, version = MAX_VERSION) => Math.floor((dataBytes(version, level) * 8 - headerBits(version)) / 8);

// ── bytes ────────────────────────────────────────────────────────────────
function dataCodewords(bytes: Uint8Array, version: number, level: EcLevel): number[] {
  const bits: number[] = [];
  const put = (v: number, n: number) => { for (let i = n - 1; i >= 0; i--) bits.push((v >> i) & 1); };
  put(0b0100, 4);
  put(bytes.length, version < 10 ? 8 : 16);
  bytes.forEach((b) => put(b, 8));
  const room = dataBytes(version, level) * 8;
  put(0, Math.min(4, room - bits.length));
  while (bits.length % 8) bits.push(0);
  const out: number[] = [];
  for (let i = 0; i < bits.length; i += 8) out.push(bits.slice(i, i + 8).reduce((v, b) => v * 2 + b, 0));
  for (let pad = 0xec; out.length < room / 8; pad ^= 0xec ^ 0x11) out.push(pad);
  return out;
}

/** Split into blocks, add error correction to each, then deal the bytes out block by block. */
function interleave(data: number[], version: number, level: EcLevel): number[] {
  const row = LEVELS[level].row, n = BLOCKS[row][version - 1], ec = EC_BYTES[row][version - 1];
  const total = totalBytes(version), short = Math.floor(total / n) - ec, long = total % n;
  const blocks: number[][] = [];
  for (let i = 0, at = 0; i < n; i++) {
    const len = short + (i >= n - long ? 1 : 0);
    blocks.push(data.slice(at, at + len));
    at += len;
  }
  const checks = blocks.map((b) => errorBytes(b, ec));
  const out: number[] = [];
  for (let i = 0; i <= short; i++) for (const b of blocks) if (i < b.length) out.push(b[i]);
  for (let i = 0; i < ec; i++) for (const c of checks) out.push(c[i]);
  return out;
}

// ── the square ───────────────────────────────────────────────────────────
export const MASKS: ((r: number, c: number) => boolean)[] = [
  (r, c) => (r + c) % 2 === 0,
  (r) => r % 2 === 0,
  (_, c) => c % 3 === 0,
  (r, c) => (r + c) % 3 === 0,
  (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0,
  (r, c) => ((r * c) % 2) + ((r * c) % 3) === 0,
  (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2 === 0,
  (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2 === 0,
];

/** The 15 format bits: level and mask, BCH(15,5), masked. */
export function formatBits(level: EcLevel, mask: number): number {
  const d = (LEVELS[level].bits << 3) | mask;
  let r = d;
  for (let i = 0; i < 10; i++) r = (r << 1) ^ ((r >> 9) * 0x537);
  return ((d << 10) | r) ^ 0x5412;
}

/** The 18 version bits (7 and up): BCH(18,6). */
export function versionBits(version: number): number {
  let r = version;
  for (let i = 0; i < 12; i++) r = (r << 1) ^ ((r >> 11) * 0x1f25);
  return (version << 12) | r;
}

/** Everything that isn't data: finders, timing, alignment, version. `fixed` marks the modules data must skip. */
export function frame(version: number): { dark: boolean[][]; fixed: boolean[][] } {
  const size = version * 4 + 17;
  const grid = () => Array.from({ length: size }, () => new Array<boolean>(size).fill(false));
  const dark = grid(), fixed = grid();
  const set = (r: number, c: number, on: boolean) => {
    if (r < 0 || c < 0 || r >= size || c >= size) return;
    dark[r][c] = on;
    fixed[r][c] = true;
  };
  for (let i = 0; i < size; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  for (const [r, c] of [[3, 3], [3, size - 4], [size - 4, 3]]) {
    for (let y = -4; y <= 4; y++) for (let x = -4; x <= 4; x++) {
      const d = Math.max(Math.abs(x), Math.abs(y));
      set(r + y, c + x, d !== 2 && d !== 4);
    }
  }
  const at = alignment(version), last = at.length - 1;
  at.forEach((r, i) => at.forEach((c, j) => {
    if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) return;
    for (let y = -2; y <= 2; y++) for (let x = -2; x <= 2; x++) set(r + y, c + x, Math.max(Math.abs(x), Math.abs(y)) !== 1);
  }));
  drawFormat(set, size, 0);
  if (version >= 7) {
    const bits = versionBits(version);
    for (let i = 0; i < 18; i++) {
      const on = ((bits >> i) & 1) === 1, a = size - 11 + (i % 3), b = Math.floor(i / 3);
      set(a, b, on);
      set(b, a, on);
    }
  }
  return { dark, fixed };
}

function drawFormat(set: (r: number, c: number, on: boolean) => void, size: number, bits: number) {
  const bit = (i: number) => ((bits >> i) & 1) === 1;
  for (let i = 0; i <= 5; i++) set(i, 8, bit(i));
  set(7, 8, bit(6));
  set(8, 8, bit(7));
  set(8, 7, bit(8));
  for (let i = 9; i < 15; i++) set(8, 14 - i, bit(i));
  for (let i = 0; i < 8; i++) set(8, size - 1 - i, bit(i));
  for (let i = 8; i < 15; i++) set(size - 15 + i, 8, bit(i));
  set(size - 8, 8, true);                                            // the one that's always dark
}

/** Data modules in reading order: two columns at a time from the right, up then down, skipping the timing column. */
export function path(fixed: boolean[][]): [number, number][] {
  const size = fixed.length, out: [number, number][] = [];
  let up = true;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let i = 0; i < size; i++) {
      const r = up ? size - 1 - i : i;
      for (const c of [right, right - 1]) if (!fixed[r][c]) out.push([r, c]);
    }
    up = !up;
  }
  return out;
}

/** The standard's four penalties: long runs, 2×2 blocks, finder look-alikes, and an uneven share of dark. */
export function penalty(dark: boolean[][]): number {
  const n = dark.length;
  let score = 0, on = 0;
  const LIKE = ["10111010000", "00001011101"];
  for (const turn of [false, true]) {
    for (let i = 0; i < n; i++) {
      let line = "";
      for (let j = 0; j < n; j++) line += (turn ? dark[j][i] : dark[i][j]) ? "1" : "0";
      for (const run of line.match(/0+|1+/g) ?? []) if (run.length >= 5) score += run.length - 2;
      for (let j = 0; j + 11 <= n; j++) if (LIKE.includes(line.slice(j, j + 11))) score += 40;
    }
  }
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
    if (dark[r][c]) on++;
    if (r + 1 < n && c + 1 < n && dark[r][c] === dark[r][c + 1] && dark[r][c] === dark[r + 1][c] && dark[r][c] === dark[r + 1][c + 1]) score += 3;
  }
  return score + Math.floor(Math.abs((on * 100) / (n * n) - 50) / 5) * 10;
}

/** The smallest code that holds `text` at `level`. Throws when it's too long for version 10. */
export function qr(text: string, level: EcLevel = "M", wantMask?: number): Qr {
  const bytes = new TextEncoder().encode(text);
  let version = 1;
  while (version <= MAX_VERSION && bytes.length > capacity(level, version)) version++;
  if (version > MAX_VERSION) throw new Error(`Too long for a label: ${bytes.length} bytes, at most ${capacity(level)}.`);
  const stream = interleave(dataCodewords(bytes, version, level), version, level);
  const base = frame(version), cells = path(base.fixed), size = base.dark.length;
  let best: Qr | null = null, least = Infinity;
  for (const mask of wantMask === undefined ? MASKS.keys() : [wantMask]) {
    const dark = base.dark.map((r) => r.slice());
    cells.forEach(([r, c], i) => {
      const bit = i < stream.length * 8 && ((stream[i >> 3] >> (7 - (i & 7))) & 1) === 1;
      dark[r][c] = bit !== MASKS[mask](r, c);
    });
    drawFormat((r, c, on) => { dark[r][c] = on; }, size, formatBits(level, mask));
    const score = penalty(dark);
    if (score < least) { least = score; best = { size, version, mask, level, dark }; }
  }
  return best!;
}

/** One SVG path for all dark modules, a rectangle per run, with the origin at the first module. */
export function qrPath(code: Qr): string {
  let d = "";
  code.dark.forEach((row, r) => {
    for (let c = 0; c < row.length; c++) {
      if (!row[c]) continue;
      let w = 1;
      while (row[c + w]) w++;
      d += `M${c} ${r}h${w}v1h-${w}z`;
      c += w;
    }
  });
  return d;
}
