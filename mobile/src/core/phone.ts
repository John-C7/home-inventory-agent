import { AWAY, Client, type Computer } from "./client";
import { collector } from "./collections";
import { applyChanges, beforeOf, HERE, names, placesWithMine, withMine } from "./copy";
import { aboutProduct, add, CRASHES, drop, hopeless, insist, next, prepare, retry, send, tidy } from "./outbox";
import type { Files, Pictures } from "./pictures";
import { ASIDE, difference, fromRows, type Kept, toRows } from "./rows";
import { emptyHome, furnitureOf } from "./start";
import type { Before, Box, Change, Copy, Item, Op, Place } from "./types";

/** Where the phone keeps the home and what you did: small rows (rows.ts). `write` does all of it or nothing, and resolves when it's
 *  safely written. Null removes a row. */
export interface Store {
  all(): Promise<Record<string, string>>;
  write(changes: Record<string, string | null>): Promise<void>;
}
/** Where the phone keeps its key. */
export interface Secrets {
  get(key: string): Promise<string | null>;
  set(key: string, value: string): Promise<void>;
  remove(key: string): Promise<void>;
}

export interface State extends Box {
  ready: boolean;
  computer: Computer | null;
  copy: Copy | null;
  /** The copy with your own waiting changes on top. */
  items: Record<string, Item>;
  places: Place[];
  /** The home is only on this phone: there's no computer yet. */
  local: boolean;
  syncing: boolean;
  /** Why the last sync didn't work. Null: it did. */
  problem: string | null;
  /** The computer doesn't know this phone any more. */
  unpaired: boolean;
  /** Rows that couldn't be read and were set aside. */
  aside: number;
}

const NOTHING: Box = { ops: [], ids: {}, behind: 0 };
const EMPTY: State = { ...NOTHING, ready: false, computer: null, copy: null, items: {}, places: [], local: false, syncing: false, problem: null, unpaired: false, aside: 0 };
const REMEMBERED = 200;
/** Nothing is lost: it all waits until the computer can take it. */
export const OLDER = "What you did here waits: lastseen on your computer can't keep product details yet. Update it there.";
export const UNREADABLE = "This phone can't read what lastseen keeps on it. Unlock it, or start it again.";

/** You left, or paired again, while this was still going on. */
class Over extends Error {}

/** The whole app without its screens: the copy of the home, the outbox, and keeping both in step with the computer. */
export class Phone {
  state: State = EMPTY;
  private listeners = new Set<() => void>();
  private client: Client | null = null;
  private running: Promise<void> | null = null;
  private again = false;
  private opening: Promise<void> | null = null;
  private line: Promise<unknown> = Promise.resolve();
  /** Changes that left the outbox since the app opened, so that Undo still works on them. */
  private done = new Map<string, Op>();

  /** The rows as they were last written. */
  private rows = new Map<string, unknown>();

  constructor(private store: Store, private secrets: Secrets, private newId: () => string,
              private go?: typeof fetch, private clock: () => Date = () => new Date(), private files?: Files, private pictures?: Pictures) {}

  subscribe = (f: () => void) => {
    this.listeners.add(f);
    return () => { this.listeners.delete(f); };
  };
  get = () => this.state;

  private set(part: Partial<State>) {
    const s = { ...this.state, ...part };
    if (part.copy !== undefined || part.ops || part.ids || part.behind !== undefined) {
      s.items = s.copy ? withMine(s.copy, s) : {};
      s.places = s.copy ? placesWithMine(s.copy, s) : [];
    }
    s.local = !!s.copy?.here && !s.computer;
    this.state = s;
    this.listeners.forEach((f) => f());
  }

  /** One at a time, so nothing is worked out from an outbox that another step is just changing. */
  private inLine<T>(step: () => Promise<T>): Promise<T> {
    const done = this.line.then(step);
    this.line = done.catch(() => undefined);
    return done;
  }

  /** First written down, then shown: what you see is what this phone will still know tomorrow. */
  private async write(part: Partial<Kept>, more: Partial<State> = {}) {
    const now = toRows({ ...this.state, ...part }), changes = difference(this.rows, now);
    if (Object.keys(changes).length) await this.store.write(changes);
    this.rows = now;
    this.set({ ...part, ...more });
  }

  /** Throws when the phone can't be read just now. That mustn't look like an empty outbox: the next change would write over it. */
  open(): Promise<void> {
    return this.opening ??= this.read().finally(() => { this.opening = null; });       // two at once would undo each other's work
  }

  private async read(): Promise<void> {
    if (this.state.ready) return;
    try {
      const text = await this.secrets.get("computer"), found = await this.store.all(), { kept, broken } = fromRows(found);
      let computer: Computer | null = null;
      try { computer = text ? (JSON.parse(text) as Computer) : null; } catch { await this.secrets.set("computer.unreadable", text!); }
      // What you did here is all there is of a home that never had a computer.
      if (!kept.copy && !text && kept.ops.length) kept.copy = emptyHome(this.clock());
      const now = toRows(kept);
      if (broken.length) {
        // Set aside, for someone who can make sense of it, and the rest put right in the same step: the next start sees nothing broken.
        const change: Record<string, string | null> = {};
        for (const [k, v] of now) if (JSON.stringify(v) !== found[k]) change[k] = JSON.stringify(v);
        for (const k of Object.keys(found)) if (!now.has(k) && !k.startsWith(ASIDE)) change[k] = null;
        for (const k of broken) change[ASIDE + k] = found[k]!;
        await this.store.write(change);
        for (const [k, v] of Object.entries(change)) if (v === null) delete found[k]; else found[k] = v;
      }
      this.rows = now;
      for (const k of now.keys()) if (!(k in found)) now.delete(k);
      for (const k of Object.keys(found)) if (!now.has(k) && !k.startsWith(ASIDE)) now.set(k, undefined);
      this.client = computer && new Client(computer.address, computer.key, this.go);
      const aside = Object.keys(found).filter((k) => k.startsWith(ASIDE)).length;
      // A copy of a computer's home without the key to it: the phone was restored, or its keys were reset. It has to be paired again.
      this.set({ ...NOTHING, ...kept, ready: true, computer, problem: null, aside, unpaired: !computer && !!kept.copy && !kept.copy.here });
      const used = new Set(kept.ops.flatMap((o) => (o.change.kind === "photo" ? [o.change.file] : [])));
      if (!aside) for (const f of await this.files?.kept().catch(() => []) ?? []) if (!used.has(f)) await this.files?.drop(f).catch(() => undefined);
      await this.pictures?.open().catch(() => undefined);
    } catch (e) {
      this.set({ problem: UNREADABLE });
      throw e;
    }
  }

  /** Begin a home on this phone, with some rooms, and no computer. */
  async begin(rooms: string[]): Promise<void> {
    await this.inLine(async () => {
      if (this.state.copy || this.state.computer) return;
      let ops = this.state.ops;                              // something may still wait here from before
      const place = (name: string, is: "room" | "zone", parent: string) => {
        const id = this.newId();
        ops = add(ops, id, { kind: "place", name, is, parent }, this.clock());
        return `new:${id}`;
      };
      for (const room of rooms) {
        const id = place(room, "room", "home");
        for (const f of furnitureOf(room)) place(f, "zone", id);
      }
      await this.write({ copy: emptyHome(this.clock()), ops });
    });
  }

  /** After pairing. The outbox stays: what you noted while the key was gone, or under the computer's old name, still gets there. So
   *  does a home that began on this phone: everything in it is still in the outbox. */
  async use(computer: Computer): Promise<void> {
    await this.inLine(async () => {
      await this.secrets.set("computer", JSON.stringify(computer));
      this.client = new Client(computer.address, computer.key, this.go);
      this.set({ computer, unpaired: false, problem: null });
    });
    await this.sync();
  }

  /** Forget the computer, the copy, the pictures and everything that's waiting. */
  async leave(): Promise<void> {
    this.client = null;                                       // whatever is still going on stops at its next step
    await this.inLine(async () => {
      this.client = null;                                     // pairing may just have made a new one
      await this.secrets.remove("computer");
      await this.secrets.remove("computer.unreadable");
      await this.store.write(Object.fromEntries(Object.keys(await this.store.all()).map((k) => [k, null])));
      this.rows = new Map();
      this.done.clear();
      this.set({ ...NOTHING, copy: null, computer: null, unpaired: false, problem: null, aside: 0 });
      await this.pictures?.clear().catch(() => undefined);
    });
  }

  /** Something you did. It's written down before this resolves, and sent when the computer can be reached. Gives its id, for undo. */
  async do(change: Change): Promise<string> {
    const id = this.newId();
    await this.inLine(async () => {
      if (!this.state.copy && !this.state.computer) throw new Error("not paired");
      const { ops, items, ids } = this.state;
      let c = change, before: Before | undefined;
      if (c.kind === "undo") {
        const of = c.of, it = ops.find((o) => o.id === of) ?? this.done.get(of);
        c = { ...c, commit: c.commit ?? it?.commit, what: it?.change, before: this.known(it?.before) };
      } else if ("item" in c) {
        const item = items[names(ids)(c.item)];
        before = item && beforeOf(item, c);
      }
      const now = add(ops, id, c, this.clock(), before);
      await this.write({ ops: this.state.local ? tidy(now) : now });
      await this.dropPictures(ops);
    });
    void this.sync();
    return id;
  }

  /** What a thing was before, in the computer's words: a photo that was only here then has a name there now. */
  private known(before?: Before): Before | undefined {
    if (!before?.photo?.startsWith(HERE)) return before;
    const file = before.photo.slice(HERE.length), of = [...this.state.ops, ...this.done.values()].find((o) => o.change.kind === "photo" && o.change.file === file);
    if (of?.uploaded) return { ...before, ...of.uploaded };
    // The computer never took that one, so it still has the one before it.
    return of ? this.known({ ...before, ...of.before }) : { ...before, photo: null, picture: null };
  }

  /** Pictures taken here that no change needs any more. */
  private async dropPictures(before: Op[]) {
    const files = (ops: Op[]) => ops.flatMap((o) => (o.change.kind === "photo" ? [o.change.file] : []));
    const left = new Set(files(this.state.ops));
    for (const f of files(before)) if (!left.has(f)) await this.files?.drop(f).catch(() => undefined);
  }

  /** Leave out a change that was refused. */
  dismiss = (id: string) => this.inLine(async () => {
    const { ops } = this.state;
    await this.write({ ops: drop(ops, id) });
    await this.dropPictures(ops);
  });

  /** Send a change again that went wrong on the computer. */
  async retry(id: string): Promise<void> {
    await this.inLine(() => this.write({ ops: retry(this.state.ops, id) }));
    void this.sync();
  }

  async keepMine(id: string): Promise<void> {
    await this.inLine(() => this.write({ ops: insist(this.state.ops, id, this.newId(), this.clock()) }));
    void this.sync();
  }

  /** Send what's waiting, then get what changed. One at a time: a call during a sync makes it go round once more. */
  sync(): Promise<void> {
    if (this.running) {
      this.again = true;
      return this.running;
    }
    this.running = (async () => {
      this.set({ syncing: true });
      do {
        this.again = false;
        try {
          await this.round();
        } catch (e) {
          if (!(e instanceof Over)) this.set({ problem: "This phone couldn't write its own copy. Is its storage full?" });
        }
      } while (this.again);
      this.running = null;
      this.set({ syncing: false });
    })();
    return this.running;
  }

  private async round(): Promise<void> {
    const client = this.client;
    if (!client || this.state.unpaired) return;
    /** A step of this round: not taken any more once you left or paired again. */
    const step = <T>(f: () => Promise<T>) => this.inLine(async () => {
      if (client !== this.client) throw new Over();
      return f();
    });
    const failed = (problem: string, unpaired = false) => step(async () => this.set({ problem, unpaired }));

    if (this.state.ops.some((o) => o.state === "waiting" && !o.request)) {
      const r = await client.call("GET", "/api/health");      // whose clock is right, just before a time is sent
      if (r.type === "nothing") return failed(r.why);
      if (r.type === "ok" && (r.body?.shape ?? 0) < 3 && this.state.ops.some((o) => o.state === "waiting" && !o.request && aboutProduct(o))) return failed(OLDER);
    }
    for (;;) {
      // The request is written down before it's sent: a retry after a crash must be the same one.
      const op = await step(async () => {
        const op = next(this.state.ops);
        if (!op) return null;
        const lost = hopeless(this.state, op);
        if (lost) {
          const of = op.change.kind === "undo" ? op.change.of : null, target = this.state.ops.find((o) => o.id === of);
          // An undo of something that was refused has done its work, and takes that along. Anything else is told.
          const rest = drop(this.state.ops, op.id);
          await this.write({ ops: !of ? this.replaced({ ...op, state: "refused", why: lost }) : target && !target.unsure ? drop(rest, of) : rest });
          return { ...op, state: "refused" as const };
        }
        if (op.change.kind === "photo" && !op.request && !op.uploaded) return op;         // first the picture itself
        const behind = client.behind ?? this.state.behind;
        const ready = prepare({ ...this.state, behind }, op, Date.now() + behind);
        if (ready !== op) await this.write({ ops: this.replaced(ready), behind });
        return ready;
      });
      if (!op) break;
      if (op.change.kind === "photo" && op.state === "waiting" && !op.request) {
        const r = await this.upload(client, op, op.change);
        if (r.op && r.later) await step(() => this.write({ ops: this.replaced(r.op!) }));
        if (r.later) return failed(r.later, r.unpaired);
        await step(() => this.write({ ops: this.replaced(r.op!) }));
        continue;
      }
      if (!op.request) continue;
      const { op: after, outcome, why, item } = await send(client, op);
      if (outcome === "not paired") return failed(why ?? "", true);
      if (outcome !== "later" || after.crashes) {
        await step(() => this.write({ ops: this.replaced(after), ...(item && { ids: recent({ ...this.state.ids, [op.id]: item }, this.state.ops) }) }));
      }
      if (outcome === "later") return failed(why ?? AWAY);
    }

    const saved = new Set(this.state.ops.filter((o) => o.state === "saved").map((o) => o.id));
    const since = this.state.copy?.head;
    let r = await client.call("GET", `/api/changes${since ? `?since=${since}` : ""}`);
    // The computer was updated and tells more about each thing now: the copy has to be told all of it once.
    if (r.type === "ok" && r.body?.full === false && (r.body.shape ?? 0) !== (this.state.copy?.shape ?? 0)) r = await client.call("GET", "/api/changes");
    if (r.type === "nothing") return failed(r.why);
    if (r.type === "refused") return failed(r.body.detail, r.status === 401);
    if (typeof r.body?.head !== "string" || !Array.isArray(r.body.items)) return failed(AWAY);
    await step(async () => {
      const copy = applyChanges(this.state.copy, r.body, this.clock()), ops = this.state.ops;
      // What was saved before this answer is in it, so those can go, except what a waiting undo still needs.
      const needed = new Set(ops.flatMap((o) => ((o.state === "waiting" || o.unsure) && o.change.kind === "undo" ? [o.change.of] : [])));
      const left = ops.filter((o) => !saved.has(o.id) || needed.has(o.id));
      ops.filter((o) => !left.includes(o)).forEach((o) => this.done.set(o.id, o));
      await this.write({ copy, ops: left, behind: client.behind ?? this.state.behind }, { problem: null });      // together, or not at all
      await this.dropPictures(ops);
    });
    if (this.state.copy) void this.pictures?.follow(Object.values(this.state.items), client).catch(() => undefined);
  }

  /** Send the picture itself. What's in the catalog is cut out on the computer; anything else is kept as it is. */
  private async upload(client: Client, op: Op, c: Change & { kind: "photo" }): Promise<{ op?: Op; later?: string; unpaired?: boolean }> {
    const refused = (why: string) => ({ op: { ...op, state: "refused" as const, why } });
    const form = async () => {
      const part = await this.files?.part(c.file);
      if (!part) return null;
      const f = new FormData();
      f.append("file", part as Blob, "photo.jpg");
      return f;
    };
    const item = this.state.items[names(this.state.ids)(c.item)], body = await form();
    if (!item) return refused("The thing it's about isn't there any more.");
    if (!body) return refused("The picture isn't on this phone any more.");
    // Cutting out went wrong before, or took too long: then as it is.
    const where = op.crashes ? null : collector(this.state.copy?.categories ?? [])(item);
    let r = where ? await client.call("POST", `/api/closet/digitise?collection=${where}`, body) : null;
    // One that came already cut out has no photo beside it, so it's both.
    const cut = r?.type === "ok" && (r.body?.photo || r.body?.picture)
      ? { photo: (r.body.photo ?? r.body.picture) as string, picture: (r.body.picture ?? null) as string | null } : null;
    if (cut) return { op: { ...op, uploaded: cut } };
    if (!r || r.type === "refused" && r.status !== 401 || r.type === "nothing" && r.crashed) r = await client.call("POST", "/api/photos", (await form())!);
    if (r.type === "nothing") {
      const crashes = (op.crashes ?? 0) + Number(!!(r.crashed || r.late));
      // One picture that always goes wrong mustn't hold up everything after it.
      if (crashes >= CRASHES) return { op: { ...op, crashes, state: "refused", unsure: true, why: r.why } };
      return { op: { ...op, crashes }, later: r.why };
    }
    if (r.type === "refused") return r.status === 401 ? { later: r.body.detail, unpaired: true } : refused(r.body.detail);
    return { op: { ...op, uploaded: { photo: r.body.sha, picture: null } } };
  }

  private replaced = (op: Op) => this.state.ops.map((o) => (o.id === op.id ? op : o));
}

/** The newest ones, and all that a waiting change still speaks of. */
export const recent = (ids: Record<string, string>, ops: Op[]) => {
  const here = new Set(ops.map((o) => o.id));                 // the copy doesn't have those yet
  const needed = ops.filter((o) => o.state !== "saved").map((o) => JSON.stringify(o.change)).join(), all = Object.entries(ids);
  return Object.fromEntries(all.filter(([op], n) => n >= all.length - REMEMBERED || needed.includes(op) || here.has(op)));
};
