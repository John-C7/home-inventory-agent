import type { Client } from "./client";
import { HERE } from "./copy";
import type { Item } from "./types";

/** The app's own folders for pictures. `taken`: what you photographed here, until the computer has it. `seen`: copies of the computer's. */
export interface Files {
  /** Keep a picture the camera or the gallery gave; answers its name. */
  take(uri: string): Promise<string>;
  /** Something `FormData` can send. Null: it's gone. */
  part(name: string): Promise<unknown>;
  drop(name: string): Promise<void>;
  /** What's in `taken`. */
  kept(): Promise<string[]>;
  /** What's in `seen`, by id. */
  seen(): Promise<string[]>;
  fetch(sha: string, url: string, headers: Record<string, string>): Promise<boolean>;
  forget(shas: string[]): Promise<void>;
  /** An address for an <Image>. */
  uri(where: "taken" | "seen", name: string): string;
  clear(): Promise<void>;
}

const AT_ONCE = 4, TRIES = 3;

/** What a thing looks like. */
export const shownPicture = (i: Item) => i.picture ?? i.photo ?? null;

/** Pictures on the phone: they're fetched once, after a sync, and shown from the phone from then on, also without a network. */
export class Pictures {
  private have = new Set<string>();
  private listeners = new Set<() => void>();
  private running: Promise<void> | null = null;
  private todo: { items: Item[]; client: Client } | null = null;
  /** Goes up when you leave: what was still on its way then mustn't stay. */
  private turn = 0;
  /** How often each failed although the computer answered: it may not have it any more. */
  private failed = new Map<string, number>();
  /** Counts up when there's a new one to show. */
  version = 0;

  constructor(private files: Files) {}

  subscribe = (f: () => void) => {
    this.listeners.add(f);
    return () => { this.listeners.delete(f); };
  };
  get = () => this.version;
  private tell() { this.version++; this.listeners.forEach((f) => f()); }

  async open(): Promise<void> {
    this.have = new Set(await this.files.seen());
    this.tell();
  }

  /** Null: it isn't on this phone (yet), so a drawing is shown. */
  uri(sha: string | null): string | null {
    if (!sha) return null;
    if (sha.startsWith(HERE)) return this.files.uri("taken", sha.slice(HERE.length));
    return this.have.has(sha) ? this.files.uri("seen", sha) : null;
  }

  /** Fetch what's missing and forget what no thing has any more. One round at a time, and once more for what you did during it. What
   *  fails is tried after the next sync. */
  follow(items: Item[], client: Client): Promise<void> {
    this.todo = { items, client };
    return this.running ??= (async () => {
      for (let t = this.todo; t; t = this.todo) { this.todo = null; await this.round(t.items, t.client); }
    })().finally(() => { this.running = null; });
  }

  private async round(items: Item[], client: Client): Promise<void> {
    const wanted = new Set(items.filter((i) => !i.archived).map(shownPicture).filter((s): s is string => !!s && !s.startsWith(HERE)));
    const old = [...this.have].filter((s) => !wanted.has(s));
    if (old.length) { await this.files.forget(old); old.forEach((s) => this.have.delete(s)); }
    const missing = [...wanted].filter((s) => !this.have.has(s) && (this.failed.get(s) ?? 0) < TRIES), turn = this.turn;
    let lost = false;
    await Promise.all(Array.from({ length: AT_ONCE }, async () => {
      for (let sha = missing.shift(); sha && !lost && turn === this.turn; sha = missing.shift()) {
        const { url, headers } = client.picture(sha);
        if (await this.files.fetch(sha, url, headers).catch(() => false)) {
          if (turn !== this.turn) { if (!this.have.has(sha)) await this.files.forget([sha]).catch(() => undefined); return; }
          this.have.add(sha);
          this.tell();
        } else if ((await client.call("GET", "/api/health")).type === "ok") this.failed.set(sha, (this.failed.get(sha) ?? 0) + 1);      // only this one
        else lost = true;
      }
    }));
  }

  async clear(): Promise<void> {
    this.turn++;
    this.todo = null;
    this.failed.clear();
    await this.files.clear();
    this.have.clear();
    this.tell();
  }
}
