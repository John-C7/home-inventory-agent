/** The real product behind a thing (spec 067), without any screen: addresses, and what to share. `mobile/src/core/product.ts` is a copy of this
 *  file, and `clean_url` in `backend/lastseen/products.py` follows the same rules: `backend/tests/fixtures/links.json` holds all three to them. */

export interface ProductLink { url: string; title?: string | null; similar?: boolean | null }
export interface Product { code?: string | null; links?: ProductLink[] }
/** What's said about a thing when it's shared or looked for. Nothing else about it is ever looked at here. */
export interface About { name: string; brand?: string | null; model?: string | null; color?: string | null; product?: Product | null }

export const MAX_LINKS = 6;
const MAX_URL = 800;
const TRACKING = /^(utm_\w+|gclid|gbraid|wbraid|dclid|fbclid|msclkid|srsltid|ttclid|yclid|igshid|mc_cid|mc_eid|_ga|_gl)$/i;
const HOST = /^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,63}|xn--[a-z0-9-]{2,59})$/;
const AT_HOME = [".local", ".localhost", ".internal", ".lan", ".home", ".home.arpa", ".ts.net", ".test", ".invalid", ".localdomain", ".intranet", ".corp", ".fritz.box", ".nip.io", ".sslip.io"];
// eslint-disable-next-line no-control-regex
const BAD = /[\x00-\x20\x7f-\xa0\u1680\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff\ud800-\udfff<>"'`\\{}|^]/;
// eslint-disable-next-line no-control-regex
const AROUND = /^[\x00-\x20\x7f-\xa0\u1680\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff]+|[\x00-\x20\x7f-\xa0\u1680\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff]+$/g;
const ADDRESS = /^(https?):\/\/([^/?#@:]+)(\/[^?#]*)?(?:\?([^#]*))?(?:#.*)?$/i;

/** An ordinary public web address without what shops add to follow you, or null. */
export function cleanUrl(text: string): string | null {
  let t = text.replace(AROUND, "");
  if (!t || BAD.test(t)) return null;
  if (!t.slice(0, 12).includes("://")) t = `https://${t}`;
  const m = ADDRESS.exec(t);
  if (!m) return null;
  const host = m[2]!.toLowerCase();
  if (!HOST.test(host) || AT_HOME.some((e) => `.${host}`.endsWith(e))) return null;
  const kept = (m[4] ?? "").split("&").filter((q) => q && !TRACKING.test(q.split("=")[0]!));
  const rest = ((m[3] || "/") + (kept.length ? `?${kept.join("&")}` : "")).replace(/[^\x00-\x7f]+/g, encodeURIComponent);
  const out = `${m[1]!.toLowerCase()}://${host}${rest}`;
  return out.length <= MAX_URL ? out : null;
}

/** "adidas.co.uk": where a link goes. */
export const shopOf = (url: string) => (/^https?:\/\/([^/?#]+)/i.exec(url)?.[1] ?? "").toLowerCase().replace(/^(www\d?|m|shop|store)\.(?=.+\.)/, "");

/** The page to buy this very thing again. A similar one doesn't count. */
export const linkOf = (p: Product | null | undefined) => p?.links?.filter((l) => !l.similar).map((l) => cleanUrl(l.url)).find(Boolean) ?? null;

export const tidy = (t: string | null | undefined) => (t ?? "").split(/\s+/).filter(Boolean).join(" ");
/** "B75806, adidas.co.uk": the code and where the links go. */
export const productWords = (p: Product) => [p.code, ...(p.links ?? []).map((l) => shopOf(l.url) + (l.similar ? " (similar)" : ""))].filter(Boolean).join(", ");

const made = (a: About) => tidy(`${a.brand ?? ""} ${a.model ?? ""}`);
const withColour = (what: string, colour: string | null | undefined) => {
  const c = tidy(colour);
  return c && !what.toLowerCase().includes(c.toLowerCase()) ? `${what}, ${c}` : what;
};

/** What a friend gets: which product it is and where to buy it. Never where yours is, what you paid or what you wrote about it. */
export function shareText(a: About): string {
  const make = made(a), same = linkOf(a.product), like = a.product?.links?.[0]?.url;
  return [withColour(make ? (tidy(a.name).toLowerCase().includes(make.toLowerCase()) ? tidy(a.name) : `${tidy(a.name)}: ${make}`) : tidy(a.name), a.color),
    a.product?.code && `Product code ${a.product.code}`, same ?? (like && `Something like it: ${like}`)].filter(Boolean).join("\n");
}

/** A web search for it, for you to open. */
export function searchUrl(a: About): string {
  const make = made(a), words = make ? withColour(make, a.color) : withColour(tidy(a.name), a.color);
  return `https://www.google.com/search?q=${encodeURIComponent([words.replace(",", ""), a.product?.code].filter(Boolean).join(" "))}`;
}

/** The product with one more link: the very product goes before the similar ones. Null: there's no room. */
export function withLink(p: Product | null | undefined, link: ProductLink): Product | null {
  const others = (p?.links ?? []).filter((l) => l.url !== link.url);
  if (others.length >= MAX_LINKS) return null;
  return { ...p, links: [...others, link].sort((a, b) => Number(!!a.similar) - Number(!!b.similar)) };
}

/** What a scanned code is: a shop's page in a QR code, or a product code. */
export function readScan(text: string): { url: string } | { code: string } | null {
  const t = text.trim();
  if (/^https?:/i.test(t)) { const url = cleanUrl(t); return url ? { url } : null; }
  return /^[\w .\-/+]{3,40}$/.test(t) ? { code: t } : null;
}

/** What was typed, ready to save: undefined when there's nothing, or what's wrong with the address. */
export function typed(code: string, link: string): { product?: Product } | { problem: string } {
  const url = link.trim() ? cleanUrl(link) : null;
  if (link.trim() && !url) return { problem: "That link isn't a web address. It looks like https://shop.com/the-thing." };
  const product: Product = { ...(tidy(code) && { code: tidy(code) }), ...(url && { links: [{ url }] }) };
  return Object.keys(product).length ? { product } : {};
}
