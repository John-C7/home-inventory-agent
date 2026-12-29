import { AWAY, Client, type Computer } from "./client";
import { applyChanges, names, withMine } from "./copy";
import { add, drop, hopeless, insist, next, prepare, retry, send } from "./outbox";
import type { Before, Box, Change, Copy, Item, Op } from "./types";

/** Where the phone keeps things. `set` resolves when it's safely written. */
export interface Store {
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
  syncing: boolean;
  /** Why the last sync didn't work. Null: it did. */
  problem: string | null;
  /** The computer doesn't know this phone any more. */
  unpaired: boolean;
}

const NOTHING: Box = { ops: [], ids: {}, behind: 0 };
const EMPTY: State = { ...NOTHING, ready: false, computer: null, copy: null, items: {}, syncing: false, problem: null, unpaired: false };
const REMEMBERED = 200;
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

  constructor(private store: Store, private secrets: Store, private newId: () => string,
              private go?: typeof fetch, private clock: () => Date = () => new Date()) {}

  subscribe = (f: () => void) => {
    this.listeners.add(f);
    return () => { this.listeners.delete(f); };
  };
  get = () => this.state;

  private set(part: Partial<State>) {
    const s = { ...this.state, ...part };
    if (part.copy !== undefined || part.ops || part.ids || part.behind !== undefined) s.items = s.copy ? withMine(s.copy, s) : {};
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
  private async write(part: Partial<Box>) {
    const { ops, ids, behind } = { ...this.state, ...part }, box: Box = { ops, ids, behind };
    await this.store.set("outbox", JSON.stringify(box));
    this.set(part);
  }

  /** Throws when the phone can't be read just now. That mustn't look like an empty outbox: the next change would write over it. */
  open(): Promise<void> {
    return this.opening ??= this.read().finally(() => { this.opening = null; });       // two at once would undo each other's work
  }

  private async read(): Promise<void> {
    if (this.state.ready) return;
    const read = async <T>(from: Store, key: string): Promise<T | null> => {
      const text = await from.get(key);
      if (text === null) return null;
      try { return JSON.parse(text) as T; } catch {
        await from.set(`${key}.unreadable`, text);         // kept, for someone who can make sense of it
        return null;
      }
    };
    try {
      const [computer, copy, box, synced] = [await read<Computer>(this.secrets, "computer"), await read<Copy>(this.store, "copy"),
        await read<Box>(this.store, "outbox"), await read<string>(this.store, "synced")];
      this.client = computer && new Client(computer.address, computer.key, this.go);
      this.set({ ...NOTHING, ...box, ready: true, computer, copy: copy && { ...copy, syncedAt: synced ?? copy.syncedAt }, problem: null });
    } catch (e) {
      this.set({ problem: UNREADABLE });
      throw e;
    }
  }

  /** After pairing. The outbox stays: what you noted while the key was gone, or under the computer's old name, still gets there. */
  async use(computer: Computer): Promise<void> {
    await this.inLine(async () => {
      await this.secrets.set("computer", JSON.stringify(computer));
      this.client = new Client(computer.address, computer.key, this.go);
      this.set({ computer, unpaired: false, problem: null });
    });
    await this.sync();
  }

  /** Forget the computer, the copy and everything that's waiting. */
  async leave(): Promise<void> {
    this.client = null;                                       // whatever is still going on stops at its next step
    await this.inLine(async () => {
      this.client = null;                                     // pairing may just have made a new one
      await this.secrets.remove("computer");
      await this.secrets.remove("computer.unreadable");
      for (const key of ["outbox", "copy", "synced", "outbox.unreadable", "copy.unreadable"]) await this.store.remove(key);
      this.done.clear();
      this.set({ ...NOTHING, copy: null, computer: null, unpaired: false, problem: null });
    });
  }

  /** Something you did. It's written down before this resolves, and sent when the computer can be reached. Gives its id, for undo. */
  async do(change: Change): Promise<string> {
    const id = this.newId();
    await this.inLine(async () => {
      if (!this.state.computer) throw new Error("not paired");
      const { ops, items, ids } = this.state;
      let c = change, before: Before | undefined;
      if (c.kind === "undo") {
        const of = c.of, it = ops.find((o) => o.id === of) ?? this.done.get(of);
        c = { ...c, commit: c.commit ?? it?.commit, what: it?.change, before: it?.before };
      } else if (c.kind === "seen" || c.kind === "edit") {
        const item = items[names(ids)(c.item)];
        before = item && (c.kind === "seen" ? { last_seen: item.last_seen } : { name: item.name, notes: item.notes });
      }
      await this.write({ ops: add(ops, id, c, this.clock(), before) });
    });
    void this.sync();
    return id;
  }

  /** Leave out a change that was refused. */
  dismiss = (id: string) => this.inLine(() => this.write({ ops: drop(this.state.ops, id) }));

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
          return op;
        }
        const behind = client.behind ?? this.state.behind;
        const ready = prepare({ ...this.state, behind }, op, Date.now() + behind);
        if (ready !== op) await this.write({ ops: this.replaced(ready), behind });
        return ready;
      });
      if (!op) break;
      if (!op.request) continue;
      const { op: after, outcome, why, item } = await send(client, op);
      if (outcome === "not paired") return failed(why ?? "", true);
      if (outcome !== "later" || after.crashes) {
        await step(() => this.write({ ops: this.replaced(after), ...(item && { ids: recent({ ...this.state.ids, [op.id]: item }) }) }));
      }
      if (outcome === "later") return failed(why ?? AWAY);
    }

    const saved = new Set(this.state.ops.filter((o) => o.state === "saved").map((o) => o.id));
    const since = this.state.copy?.head;
    const r = await client.call("GET", `/api/changes${since ? `?since=${since}` : ""}`);
    if (r.type === "nothing") return failed(r.why);
    if (r.type === "refused") return failed(r.body.detail, r.status === 401);
    if (typeof r.body?.head !== "string" || !Array.isArray(r.body.items)) return failed(AWAY);
    await step(async () => {
      const copy = applyChanges(this.state.copy, r.body, this.clock()), ops = this.state.ops;
      // What was saved before this answer is in it, so those can go, except what a waiting undo still needs.
      const needed = new Set(ops.flatMap((o) => ((o.state === "waiting" || o.unsure) && o.change.kind === "undo" ? [o.change.of] : [])));
      const left = ops.filter((o) => !saved.has(o.id) || needed.has(o.id));
      // First the copy, then the outbox: the other way round could show old news.
      if (r.body.full || r.body.head !== since) await this.store.set("copy", JSON.stringify(copy));
      await this.store.set("synced", JSON.stringify(copy.syncedAt));
      const box = { ops: left, ids: this.state.ids, behind: client.behind ?? this.state.behind };
      if (left.length !== ops.length) await this.store.set("outbox", JSON.stringify(box));
      ops.filter((o) => !left.includes(o)).forEach((o) => this.done.set(o.id, o));
      this.set({ copy, ...box, problem: null });
    });
  }

  private replaced = (op: Op) => this.state.ops.map((o) => (o.id === op.id ? op : o));
}

const recent = (ids: Record<string, string>) => Object.fromEntries(Object.entries(ids).slice(-REMEMBERED));
