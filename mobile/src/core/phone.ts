import { AWAY, Client, type Computer } from "./client";
import { applyChanges, withMine } from "./copy";
import { add, drop, hopeless, insist, next, prepare, send } from "./outbox";
import type { Change, Copy, Item, Op } from "./types";

/** Where the phone keeps things. `set` resolves when it's safely written. */
export interface Store {
  get(key: string): Promise<string | null>;
  set(key: string, value: string): Promise<void>;
  remove(key: string): Promise<void>;
}

export interface State {
  ready: boolean;
  computer: Computer | null;
  copy: Copy | null;
  ops: Op[];
  /** The copy with your own waiting changes on top. */
  items: Record<string, Item>;
  syncing: boolean;
  /** Why the last sync didn't work. Null: it did. */
  problem: string | null;
  /** The computer doesn't know this phone any more. */
  unpaired: boolean;
}

const EMPTY: State = { ready: false, computer: null, copy: null, ops: [], items: {}, syncing: false, problem: null, unpaired: false };

/** The whole app without its screens: the copy of the home, the outbox, and keeping both in step with the computer. */
export class Phone {
  state: State = EMPTY;
  private listeners = new Set<() => void>();
  private client: Client | null = null;
  private running: Promise<void> | null = null;
  private again = false;
  private writing: Promise<unknown> = Promise.resolve();
  /** The commits of changes that left the outbox since the app opened, so that Undo still works on them. */
  private commits = new Map<string, string>();

  constructor(private store: Store, private secrets: Store, private newId: () => string,
              private go?: typeof fetch, private clock: () => Date = () => new Date()) {}

  subscribe = (f: () => void) => {
    this.listeners.add(f);
    return () => { this.listeners.delete(f); };
  };
  get = () => this.state;

  private set(part: Partial<State>) {
    const s = { ...this.state, ...part };
    if (part.copy !== undefined || part.ops) s.items = s.copy ? withMine(s.copy, s.ops) : {};
    this.state = s;
    this.listeners.forEach((f) => f());
  }

  /** Written one after another, so an older outbox never lands on top of a newer one. */
  private keep(key: "ops" | "copy", value: unknown): Promise<void> {
    const text = JSON.stringify(value);
    const done = this.writing.then(() => this.store.set(key, text));
    this.writing = done.catch(() => undefined);
    return done;
  }

  async open(): Promise<void> {
    const read = async <T>(from: Store, key: string): Promise<T | null> => {
      try { return JSON.parse((await from.get(key)) ?? "null") as T | null; } catch { return null; }
    };
    const [computer, copy, ops] = [await read<Computer>(this.secrets, "computer"), await read<Copy>(this.store, "copy"),
      await read<Op[]>(this.store, "ops")];
    this.client = computer && new Client(computer.address, computer.key, this.go);
    this.set({ ready: true, computer, copy, ops: ops ?? [] });
  }

  /** After pairing. The outbox stays: what you noted while the key was gone, or under the computer's old name, still gets there. */
  async use(computer: Computer): Promise<void> {
    await this.secrets.set("computer", JSON.stringify(computer));
    this.client = new Client(computer.address, computer.key, this.go);
    this.set({ computer, unpaired: false, problem: null });
    await this.sync();
  }

  /** Forget the computer, the copy and everything that's waiting. */
  async leave(): Promise<void> {
    this.client = null;
    await this.secrets.remove("computer");
    await this.clear();
    this.set({ computer: null, unpaired: false, problem: null });
  }

  private async clear() {
    await this.writing;
    await this.store.remove("ops");
    await this.store.remove("copy");
    this.set({ copy: null, ops: [] });
  }

  /** Something you did. It's written down before this resolves, and sent when the computer can be reached. Gives its id, for undo. */
  async do(change: Change): Promise<string> {
    const id = this.newId();
    if (change.kind === "undo") change = { ...change, commit: change.commit ?? this.commits.get(change.of) };
    await this.change(add(this.state.ops, id, change, this.clock()));
    void this.sync();
    return id;
  }

  private change(ops: Op[]): Promise<void> {
    this.set({ ops });
    return this.keep("ops", ops);
  }

  dismiss = (id: string) => this.change(drop(this.state.ops, id));

  async keepMine(id: string): Promise<void> {
    await this.change(insist(this.state.ops, id, this.newId(), this.clock()));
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
      try {
        do {
          this.again = false;
          if (!(await this.round())) break;
        } while (this.again);
      } catch {
        this.set({ problem: "This phone couldn't write its own copy. Is its storage full?" });
      } finally {
        this.running = null;
        this.set({ syncing: false });
      }
    })();
    return this.running;
  }

  private async round(): Promise<boolean> {
    const client = this.client;
    if (!client || this.state.unpaired) return false;
    if (client.behind === null && next(this.state.ops)) {
      const r = await client.call("GET", "/api/health");      // whose clock is right, before a time is sent
      if (r.type === "nothing") return this.fail(r.why);
    }
    for (let op = next(this.state.ops); op; op = next(this.state.ops)) {
      const lost = hopeless(this.state.ops, op);
      if (lost) {
        // An undo of something that was refused has done its work. Anything else is told.
        await this.change(op.change.kind === "undo" ? drop(this.state.ops, op.id) : this.replaced({ ...op, state: "refused", why: lost }));
        continue;
      }
      op = prepare(this.state.ops, op, client.behind ?? 0);
      await this.change(this.replaced(op));                   // before it's sent: a retry after a crash must be the same request
      const { op: after, outcome, why } = await send(client, op);
      if (client !== this.client) return false;               // left, or paired with another computer meanwhile
      if (outcome === "later") {
        if (after.crashes) await this.change(this.replaced(after));
        return this.fail(why ?? AWAY);
      }
      if (after.commit) this.commits.set(op.id, after.commit);
      if (outcome === "not paired") return this.fail(why ?? "", true);
      await this.change(this.replaced(after));
    }
    const saved = new Set(this.state.ops.filter((o) => o.state === "saved").map((o) => o.id));
    const since = this.state.copy?.head;
    const r = await client.call("GET", `/api/changes${since ? `?since=${since}` : ""}`);
    if (client !== this.client) return false;
    if (r.type === "nothing") return this.fail(r.why);
    if (r.type === "refused") return this.fail(r.body.detail, r.status === 401);
    if (typeof r.body?.head !== "string" || !Array.isArray(r.body.items)) return this.fail(AWAY);
    const news = r.body.full || r.body.head !== since;
    const copy = applyChanges(this.state.copy, r.body, this.clock());
    // What was saved before this answer is in it, so those can go, except what a waiting change still builds on.
    const ops = this.state.ops, waiting = ops.filter((o) => o.state === "waiting");
    const needed = new Set(waiting.flatMap((o) => (o.change.kind === "undo" ? [o.change.of] : "item" in o.change ? [o.change.item.replace("new:", "")] : [])));
    const left = ops.filter((o) => !saved.has(o.id) || needed.has(o.id));
    this.set({ copy, ops: left, problem: null });
    if (news) await this.keep("copy", copy);                  // first the copy, then the outbox: the other way round could show old news
    if (left.length !== ops.length) await this.keep("ops", left);
    return true;
  }

  private replaced = (op: Op) => this.state.ops.map((o) => (o.id === op.id ? op : o));

  private fail(problem: string, unpaired = false): false {
    this.set({ problem, unpaired });
    return false;
  }
}
