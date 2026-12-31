import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import type { Secrets, Store } from "../src/core/phone";

/** A plain request. Not `fetch`: React Native's test environment has one of its own that goes nowhere. */
const real = async (url: string, init: RequestInit = {}): Promise<Response> => {
  if (!(init.body instanceof FormData)) return plain(url, init);
  const form = new Response(init.body), type = form.headers.get("content-type")!;
  const headers = new Headers(init.headers);
  headers.set("Content-Type", type);
  return plain(url, { ...init, headers, body: Buffer.from(await form.arrayBuffer()) });
};
const plain = (url: string, init: RequestInit = {}): Promise<Response> => new Promise((done, failed) => {
  const headers = Object.fromEntries(new Headers(init.headers).entries()), body = init.body as string | Buffer | undefined;
  const req = http.request(url, { method: init.method ?? "GET", headers: { ...headers, ...(body !== undefined && { "Content-Length": Buffer.byteLength(body) }) } }, (r) => {
    const parts: Buffer[] = [];
    r.on("data", (d: Buffer) => parts.push(d)).on("end", () => {
      const text = Buffer.concat(parts).toString("utf8"), status = r.statusCode ?? 0;
      done({ ok: status >= 200 && status < 300, status, headers: { get: (k: string) => (r.headers[k.toLowerCase()] as string) ?? null },
        text: async () => text, json: async () => JSON.parse(text), arrayBuffer: async () => new ArrayBuffer(0) } as unknown as Response);
    });
  });
  req.on("error", () => failed(new TypeError("Network request failed")));
  init.signal?.addEventListener("abort", () => req.destroy(new Error("aborted")));
  req.end(body);
});

/** The real backend, on an empty data folder or the sample home, for the tests to talk to. */
const backend = path.resolve(__dirname, "../../backend");
const python = [path.join(backend, ".venv/bin/python"), path.join(backend, ".venv/Scripts/python.exe")].find((p) => fs.existsSync(p));

export async function startComputer(sample = true) {
  if (!python) throw new Error("Install the backend first: make install");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lastseen-phone-test-"));
  const env = { ...process.env, LASTSEEN_DATA: path.join(dir, "data"), LASTSEEN_ALLOWED_HOSTS: "" };
  if (sample) spawnSync(python, ["-m", "lastseen.cli", "seed"], { cwd: backend, env });
  const port = await new Promise<number>((done) => {
    const s = net.createServer().listen(0, "127.0.0.1", () => {
      const p = (s.address() as net.AddressInfo).port;
      s.close(() => done(p));
    });
  });
  let child: ChildProcess;
  const address = `http://127.0.0.1:${port}`;
  const api = async (method: string, p: string, body?: unknown) => {
    const r = await real(address + p, { method, headers: { "X-Lastseen": "1", "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
    return r.status === 204 ? null : r.json() as Promise<any>;
  };
  const start = async () => {
    child = spawn(python, ["-m", "lastseen.cli", "serve", "--port", String(port)], { cwd: backend, env, stdio: "ignore" });
    for (let i = 0; i < 200; i++) {
      try { await real(address + "/api/health"); return; } catch { await new Promise((r) => setTimeout(r, 100)); }
    }
    throw new Error("the backend didn't start");
  };
  const stop = () => new Promise<void>((done) => { child.once("exit", () => done()); child.kill(); });
  await start();
  return { address, api, start, stop, end: async () => { await stop(); fs.rmSync(dir, { recursive: true, force: true }); } };
}
export type Computer = Awaited<ReturnType<typeof startComputer>>;

/** fetch, the way a request looks when Tailscale passes it on from a phone. `lose`: what goes wrong on the way. */
export function network() {
  const net_ = {
    lose: null as null | "request" | "answer" | "crash" | "request-crash", before: null as null | ((path: string) => Promise<void> | void), /** How many more changes get through. */
    only: null as null | number,
    /** Paths the computer has a crash on. */
    crash: null as null | RegExp, sent: [] as { method: string; path: string; op: string | null; body: string | null }[],
    fetch: (async (url: string, init: RequestInit = {}) => {
      if (net_.lose === "request") throw new TypeError("Network request failed");
      await net_.before?.(new URL(url).pathname);
      if (net_.lose === "request-crash" && init.method !== "GET") return new Response(JSON.stringify({ error: "internal", detail: "Something went wrong." }), { status: 500 });
      if (net_.crash?.test(url) && init.method !== "GET") return new Response(JSON.stringify({ error: "internal", detail: "Something went wrong." }), { status: 500 });
      if (net_.only !== null && init.method !== "GET" && net_.only-- <= 0) { net_.only = 0; throw new TypeError("Network request failed"); }
      const headers = new Headers(init.headers);
      headers.set("X-Forwarded-For", "100.64.0.9");
      net_.sent.push({ method: init.method ?? "GET", path: new URL(url).pathname, op: headers.get("X-Lastseen-Op"), body: (init.body as string) ?? null });
      const r = await real(url, { ...init, headers });
      if (net_.lose === "answer" && init.method !== "GET") { await r.arrayBuffer(); throw new TypeError("Network request failed"); }
      if (net_.lose === "crash" && init.method !== "GET") return new Response(JSON.stringify({ error: "internal", detail: "Something went wrong." }), { status: 500 });
      return r;
    }) as typeof fetch,
  };
  return net_;
}

export class Memory implements Store, Secrets {
  kept = new Map<string, string>();
  /** What goes wrong with it. */
  fails: null | "get" | "set" = null;
  get = async (k: string) => { if (this.fails === "get") throw new Error("locked"); return this.kept.get(k) ?? null; };
  set = async (k: string, v: string) => { if (this.fails === "set") throw new Error("full"); this.kept.set(k, v); };
  remove = async (k: string) => { this.kept.delete(k); };
  all = async () => { if (this.fails === "get") throw new Error("locked"); return Object.fromEntries(this.kept); };
  /** How much was written, and in how many rows. */
  wrote = { rows: 0, bytes: 0 };
  write = async (changes: Record<string, string | null>) => {
    if (this.fails === "set") throw new Error("full");
    for (const [k, v] of Object.entries(changes)) {
      this.wrote.rows++;
      this.wrote.bytes += v?.length ?? 0;
      if (v === null) this.kept.delete(k); else this.kept.set(k, v);
    }
  };
}
