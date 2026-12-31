/** Talking to lastseen on your computer. */

export interface Computer { address: string; key: string; name: string }

/** nothing: no answer, or one that says nothing about the change (it may or may not have been saved): send it again later. */
export type Reply = { type: "ok"; status: number; body: any } | { type: "refused"; status: number; body: Failure } | { type: "nothing"; why: string; crashed?: boolean; late?: boolean };
export interface Failure { error: string; detail: string; [more: string]: unknown }

const PATIENCE_MS = 20_000, PICTURE_MS = 120_000;          // a picture takes longer to send, and to cut out
export const AWAY = "Your computer can't be reached. Is it on, and is Tailscale on here and there?";

export class Client {
  /** How far this phone's clock is behind the computer's, in ms. Null until the computer has answered once. */
  behind: number | null = null;

  constructor(private address: string, private key: string | null, private go: typeof fetch = (...a) => fetch(...a), private patience = PATIENCE_MS) {}

  /** Where a picture is, for whatever downloads it. */
  picture = (sha: string) => ({ url: `${this.address}/api/photos/${sha}`, headers: { "X-Lastseen": "1", ...(this.key && { Authorization: `Bearer ${this.key}` }) } });

  async call(method: "GET" | "POST" | "PATCH", path: string, body?: string | FormData, opId?: string): Promise<Reply> {
    const stop = new AbortController(), limit = body instanceof FormData ? Math.max(PICTURE_MS, this.patience) : this.patience;
    const timer = setTimeout(() => stop.abort(), limit);
    try {
      const r = await this.go(this.address + path, {
        method, body, signal: stop.signal, cache: "no-store", redirect: "error", credentials: "omit",
        headers: {
          Accept: "application/json", "X-Lastseen": "1", ...(this.key && { Authorization: `Bearer ${this.key}` }),
          ...(typeof body === "string" && { "Content-Type": "application/json" }), ...(opId && { "X-Lastseen-Op": opId }),
        },
      });
      const said = r.headers.get("date");
      // `Date` is in whole seconds, and the server only looks at its clock once a second. So up to two seconds are added: a move
      // mustn't look older than one that was saved just before it.
      if (said) this.behind = Date.parse(said) + 1999 - Date.now() || 0;
      let answer: unknown;
      try {
        answer = await r.json();
      } catch {
        return { type: "nothing", why: AWAY };             // a sign-in page, or a proxy's own error: not lastseen
      }
      if (r.ok) return { type: "ok", status: r.status, body: answer };
      const f = answer as Failure;
      if (r.status >= 500 || r.status === 408 || r.status === 429 || typeof f?.error !== "string") {
        return { type: "nothing", why: typeof f?.detail === "string" ? f.detail : AWAY, crashed: r.status === 500 };
      }
      return { type: "refused", status: r.status, body: f };
    } catch {
      return { type: "nothing", why: AWAY, late: stop.signal.aborted };
    } finally {
      clearTimeout(timer);
    }
  }
}

/** The address and the code, from the QR code on the computer (`https://…/#/pair/ABCD-EFGH`) or pasted. Only https, like `readAddress`. */
export function readLink(text: string): { address: string; code: string } | null {
  const m = /^\s*(https:\/\/[^/\s#?]+)\/?#\/pair\/([A-Za-z0-9-]{4,20})\s*$/.exec(text);
  return m ? { address: m[1]!.toLowerCase(), code: m[2]!.toUpperCase() } : null;
}

/** A typed address, tidied. Null: it can't be one. Only https: the key would be readable on the way otherwise. */
export function readAddress(text: string): string | null {
  const tidy = text.trim().toLowerCase().replace(/^(?!https?:\/\/)/, "https://").replace(/\/+$/, "");
  return /^https:\/\/[a-z0-9.-]+\.[a-z0-9-]+(:\d+)?$/.test(tidy) ? tidy : null;
}

export async function pair(address: string, code: string, name: string, go?: typeof fetch): Promise<{ computer: Computer } | { problem: string }> {
  const r = await new Client(address, null, go).call("POST", "/api/devices/pair", JSON.stringify({ code, name, app: true }));
  if (r.type === "nothing") return { problem: r.why };
  if (r.type === "refused") return { problem: r.body.detail };
  if (typeof r.body?.key !== "string") return { problem: "That address answers, but it isn't a lastseen that knows this app. Update lastseen on the computer." };
  return { computer: { address, key: r.body.key, name: r.body.name } };
}
