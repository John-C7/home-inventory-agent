import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { pair } from "../src/core/client";
import { applyChanges } from "../src/core/copy";
import { Phone } from "../src/core/phone";
import { type Computer, Memory, network, startComputer } from "./computer";

/** Spec 061, against the real backend: nothing here is a stand-in for it. */
let computer: Computer;
beforeAll(async () => { computer = await startComputer(); }, 60_000);
afterAll(() => computer.end());
beforeEach(async () => {                                 // it knows 20 phones at most
  for (const d of (await computer.api("GET", "/api/devices")).devices) await computer.api("DELETE", `/api/devices/${d.id}`);
});

let n = 0;
const newId = () => `test-operation-${String(++n).padStart(6, "0")}`;

async function newPhone(name = "Pixel", clock?: () => Date) {
  const net = network(), store = new Memory(), secrets = new Memory();
  const { code } = await computer.api("POST", "/api/devices/code");
  const paired = await pair(computer.address, code, name, net.fetch);
  if (!("computer" in paired)) throw new Error(paired.problem);
  const phone = new Phone(store, secrets, newId, net.fetch, clock);
  await phone.open();
  await phone.use(paired.computer);
  const reopen = async () => { const p = new Phone(store, secrets, newId, net.fetch, clock); await p.open(); return p; };
  return { phone, net, store, secrets, reopen };
}
/** After a test with a wrong clock: its times may be up to two seconds ahead of the next test's. */
const settle = () => new Promise((r) => setTimeout(r, 2_100));
const where = async (id: string) => (await computer.api("GET", `/api/items/${id}`)).last_seen.location;
const commits = async () => (await computer.api("GET", "/api/commits?limit=200")).commits as { subject: string; by: string | null }[];

describe("SC-061-01 pairing", () => {
  it("gets a key and a copy of the home, and the code works once", async () => {
    const { code } = await computer.api("POST", "/api/devices/code");
    const first = await pair(computer.address, code, "Pixel 9", network().fetch);
    expect(first).toMatchObject({ computer: { name: expect.stringMatching(/^Pixel 9/), key: expect.any(String) } });
    expect(await pair(computer.address, code, "Other", network().fetch)).toMatchObject({ problem: expect.stringContaining("code") });
    const { phone, secrets, store } = await newPhone();
    expect(Object.keys(phone.state.items).length).toBeGreaterThan(20);
    expect(phone.state).toMatchObject({ problem: null, unpaired: false, syncing: false });
    expect([...store.kept.values()].join()).not.toContain(JSON.parse(secrets.kept.get("computer")!).key);
  });
});

describe("SC-061-02 without the computer", () => {
  it("opens with its copy, keeps what you do and sends it in order later, with when it happened", async () => {
    const t = new Date(Date.now() - 3600_000);
    const { phone, net, reopen } = await newPhone("Away", () => t);
    net.lose = "request";
    await phone.do({ kind: "seen", item: "wallet", place: "office" });
    await phone.do({ kind: "not-here", item: "passport", place: "bag" });
    await phone.sync();
    expect(phone.state.problem).toMatch(/can't be reached/);

    const later = await reopen();                        // the app was closed in between
    expect(later.state.ops).toHaveLength(2);
    expect(later.state.items.wallet!.last_seen).toMatchObject({ location: "office", at: t.toISOString() });
    net.lose = null;
    await later.sync();
    expect(later.state.ops).toEqual([]);
    const said = await computer.api("GET", "/api/items/wallet");
    expect(Date.parse(said.last_seen.at)).toBe(Math.floor(t.getTime() / 1000) * 1000);
    expect((await commits()).slice(0, 2).map((c) => [c.subject.split(":")[0], c.by])).toEqual([["checked", "Away"], ["seen", "Away"]]);
    expect(later.state.items.wallet!.last_seen!.location).toBe("office");
  });

  it("starts again when the computer does", async () => {
    const { phone } = await newPhone();
    await computer.stop();
    await phone.do({ kind: "seen", item: "wallet", place: "bag" });
    await phone.sync();
    expect(phone.state.ops).toHaveLength(1);
    await computer.start();
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await where("wallet")).toBe("bag");
  }, 40_000);
});

describe("SC-061-03 an answer that got lost", () => {
  it("is asked for again with the very same request, and nothing is saved twice", async () => {
    const { phone, net, reopen } = await newPhone();
    const count = async () => (await computer.api("GET", "/api/storage/stats")).commits as number;
    const before = await count();
    net.lose = "answer";
    const id = await phone.do({ kind: "seen", item: "house-keys", place: "office" });
    await phone.sync();
    const later = await reopen();
    net.lose = null;
    await later.sync();
    const tries = net.sent.filter((s) => s.op === id);
    expect(tries.length).toBeGreaterThan(1);
    expect(new Set(tries.map((s) => s.body)).size).toBe(1);
    expect(await count()).toBe(before + 1);
    expect(later.state.ops).toEqual([]);
  });
});

describe("SC-061-04 undo", () => {
  it("takes back what may have been sent, and shows it at once", async () => {
    const { phone, net } = await newPhone();
    net.lose = "request";
    const was = phone.state.items.wallet!.last_seen;
    const id = await phone.do({ kind: "seen", item: "wallet", place: "hall-entry-table-key-bowl" });
    await phone.sync();
    // `request` was fixed for the try that didn't get out, so the computer may have it: only it can say
    await phone.do({ kind: "undo", of: id });
    expect(phone.state.items.wallet!.last_seen).toEqual(was);
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await where("wallet")).toBe(was!.location);
  });

  it("asks the computer to take back what it has, also after it left the outbox", async () => {
    const { phone } = await newPhone();
    const was = await where("wallet");
    const id = await phone.do({ kind: "seen", item: "wallet", place: "hall-entry-table-key-bowl" });
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await where("wallet")).toBe("hall-entry-table-key-bowl");
    await phone.do({ kind: "undo", of: id });
    await phone.sync();
    expect(await where("wallet")).toBe(was);
    expect(phone.state.items.wallet!.last_seen!.location).toBe(was);
    expect(phone.state.ops).toEqual([]);
  });
});

describe("SC-061-05 a new thing", () => {
  it("can be moved and edited before the computer knows it", async () => {
    const { phone, net } = await newPhone();
    net.lose = "request";
    const id = await phone.do({ kind: "add", name: "Parasol", place: "bag" });
    await phone.do({ kind: "seen", item: `new:${id}`, place: "office" });
    await phone.do({ kind: "edit", item: `new:${id}`, fields: { notes: "black" }, was: { notes: "" } });
    expect(phone.state.items[`new:${id}`]).toMatchObject({ name: "Parasol", notes: "black", last_seen: { location: "office" } });
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(phone.state.items.parasol).toMatchObject({ name: "Parasol", notes: "black", last_seen: { location: "office" } });
  });

  it("that's refused says so, and so does what you did with it", async () => {
    const { phone, net } = await newPhone();
    net.lose = "request";
    const id = await phone.do({ kind: "add", name: "Lamp", place: "a-place-that-is-gone" });
    await phone.do({ kind: "seen", item: `new:${id}`, place: "bag" });
    await phone.do({ kind: "seen", item: "passport", place: "bag" });
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops.map((o) => [o.state, o.why])).toEqual([["refused", expect.stringMatching(/./)], ["refused", "The thing it's about wasn't added."]]);
    expect(await where("passport")).toBe("bag");                       // the rest went on
    await phone.dismiss(id);
    expect(phone.state.ops).toEqual([]);
  });
});

describe("SC-061-06 the same thing edited on both", () => {
  it("shows both and lets you choose, and two edits in a row don't clash", async () => {
    const { phone, net } = await newPhone();
    const was = phone.state.items.wallet!.notes;
    net.lose = "request";
    await phone.do({ kind: "edit", item: "wallet", fields: { notes: "one" }, was: { notes: was } });
    await phone.do({ kind: "edit", item: "wallet", fields: { notes: "two" }, was: { notes: "one" } });
    net.lose = null;
    await phone.sync();
    expect((await computer.api("GET", "/api/items/wallet")).notes).toBe("two");

    net.lose = "request";
    const id = await phone.do({ kind: "edit", item: "wallet", fields: { notes: "mine" }, was: { notes: "two" } });
    await computer.api("PATCH", "/api/items/wallet", { notes: "theirs" });
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toMatchObject([{ id, state: "refused", clashes: { notes: { now: "theirs", yours: "mine" } } }]);
    expect(phone.state.items.wallet!.notes).toBe("theirs");
    await phone.keepMine(id);
    await phone.sync();
    expect((await computer.api("GET", "/api/items/wallet")).notes).toBe("mine");
    expect(phone.state.ops).toEqual([]);
  });
});

describe("SC-061-07 staying up to date", () => {
  it("gets what changed on the computer, and everything again after a squash", async () => {
    const { phone } = await newPhone();
    const { phone: fresh } = await newPhone("Fresh");
    await computer.api("POST", "/api/items", { name: "Torch", location: "bag" });
    await computer.api("DELETE", "/api/items/passport");
    const attic = await computer.api("POST", "/api/locations", { name: "Attic", kind: "room", parent: "home" });
    await phone.sync(); await fresh.sync();
    expect(phone.state.items.torch).toBeTruthy();
    expect(phone.state.items.passport!.archived).toBe(true);
    expect(phone.state.copy!.places.find((p) => p.id === attic.id)?.path).toEqual(["Home", "Attic"]);
    const plain = (p: Phone) => ({ ...p.state.copy, syncedAt: "" });
    expect(plain(phone)).toEqual(plain(fresh));

    await computer.api("POST", "/api/storage/archive", { squash: true });
    await phone.do({ kind: "seen", item: "torch", place: "office" });
    await phone.sync();
    expect(phone.state.problem).toBeNull();
    expect(phone.state.items.torch!.last_seen!.location).toBe("office");
    expect(applyChanges(phone.state.copy, await computer.api("GET", "/api/changes"), new Date()).items).toEqual(phone.state.copy!.items);
  }, 30_000);
});

describe("SC-061-08 a phone that was removed", () => {
  it("says so, and keeps what's waiting until it's paired again", async () => {
    const { phone, net } = await newPhone("Removed");
    const { devices } = await computer.api("GET", "/api/devices");
    await computer.api("DELETE", `/api/devices/${devices.find((d: { name: string }) => d.name === "Removed").id}`);
    await phone.do({ kind: "seen", item: "torch", place: "bag" });
    await phone.sync();
    expect(phone.state).toMatchObject({ unpaired: true, ops: [{ state: "waiting" }] });
    const { code } = await computer.api("POST", "/api/devices/code");
    const again = await pair(computer.address, code, "Removed", net.fetch);
    if ("computer" in again) await phone.use(again.computer);
    expect(phone.state).toMatchObject({ unpaired: false, ops: [] });
    expect(await where("torch")).toBe("bag");
  });
});

describe("SC-061-02 a clock that's wrong", () => {
  afterEach(settle);
  it.each([20, -20])("is put right (%i minutes off)", async (minutes) => {
    const t = Date.now() + minutes * 60_000, real = Date.now;
    Date.now = () => real() + minutes * 60_000;
    try {
      const { phone } = await newPhone("Clock", () => new Date(t));
      await phone.do({ kind: "seen", item: "torch", place: minutes > 0 ? "office" : "bag" });
      await phone.sync();
      expect(phone.state.ops).toEqual([]);
    } finally { Date.now = real; }
    const at = Date.parse((await computer.api("GET", "/api/items/torch")).last_seen.at);
    expect(Math.abs(at - Date.now())).toBeLessThan(30_000);
  });
});

/** What a review found, one test each. */
describe("SC-061-02 a phone that can't write or read just now", () => {
  it("doesn't send what it said it couldn't write down", async () => {
    const { phone, store } = await newPhone();
    store.fails = "set";
    await expect(phone.do({ kind: "add", name: "Ghost", place: null })).rejects.toThrow();
    expect(phone.state.ops).toEqual([]);
    store.fails = null;
    await phone.sync();
    expect((await computer.api("GET", "/api/items/ghost")).error).toBeTruthy();
  });
  it("waits instead of taking an outbox it can't read for an empty one, and keeps a broken one", async () => {
    const { phone, net, store, secrets } = await newPhone();
    net.lose = "request";
    await phone.do({ kind: "seen", item: "wallet", place: "bag" });
    const later = new Phone(store, secrets, newId, net.fetch);
    store.fails = "get";
    await expect(later.open()).rejects.toThrow();
    expect(later.state).toMatchObject({ ready: false, problem: expect.stringMatching(/can't read/) });
    store.fails = null;
    await later.open();
    expect(later.state).toMatchObject({ ready: true, problem: null, ops: [{ change: { item: "wallet" } }] });
    const row = [...store.kept.keys()].find((k) => k.startsWith("op:"))!;
    store.kept.set(row, "{broken");
    const broken = new Phone(store, secrets, newId, net.fetch);
    await broken.open();
    expect(broken.state.ops).toEqual([]);
    expect(store.kept.get(`unreadable:${row}`)).toBe("{broken");
    expect(Object.keys(broken.state.items).length).toBeGreaterThan(20);
  });
  it("knows after a restart when it last heard from the computer", async () => {
    let t = new Date("2026-12-01T10:00:00Z");
    const { phone, reopen } = await newPhone("Clocked", () => t);
    t = new Date("2026-12-03T10:00:00Z");
    await phone.sync();
    expect((await reopen()).state.copy!.syncedAt).toBe(t.toISOString());
  });
});

describe("SC-061-02 a clock that's put right in between", () => {
  afterEach(settle);
  it.each([[20, 0], [-20, 0], [0, -20]])("saves it all the same (%i minutes off when you tapped, %i when it's sent)", async (tapped, sent) => {
    const real = Date.now, off = (m: number) => { Date.now = () => real() + m * 60_000; };
    try {
      off(tapped);
      const { phone, net } = await newPhone("Drift", () => new Date(Date.now()));
      net.lose = "request";
      await phone.do({ kind: "seen", item: "torch", place: "bag" });
      await phone.sync();
      off(sent);
      net.lose = null;
      await phone.sync();
      expect(phone.state.ops).toEqual([]);
    } finally { Date.now = real; }
  });
  it("shows your own move at once with a clock that's slow", async () => {
    const real = Date.now;
    Date.now = () => real() - 20 * 60_000;
    try {
      const { phone, net } = await newPhone("Slow", () => new Date(Date.now()));
      await computer.api("POST", "/api/sightings", { item: "wallet", location: "bag" });
      await phone.sync();
      net.lose = "request";
      await phone.do({ kind: "seen", item: "wallet", place: "office" });
      expect(phone.state.items.wallet!.last_seen!.location).toBe("office");
    } finally { Date.now = real; }
  });
});

describe("SC-061-03 a computer that has a problem", () => {
  it("doesn't call a change refused that it may have: it asks, and Try again saves it once", async () => {
    const { phone, net } = await newPhone();
    const count = async () => (await computer.api("GET", "/api/storage/stats")).commits as number, before = await count();
    net.lose = "crash";
    const id = await phone.do({ kind: "add", name: "Kite", place: "bag" });
    await phone.do({ kind: "seen", item: `new:${id}`, place: "office" });
    for (let i = 0; i < 6; i++) await phone.sync();
    expect(phone.state.ops).toMatchObject([{ id, state: "refused", unsure: true }, { state: "refused", why: expect.stringMatching(/First see/) }]);
    net.lose = null;
    await phone.retry(id);
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await count()).toBe(before + 2);
    expect(await where("kite")).toBe("office");
  });
  it("undoes such a change on the computer too", async () => {
    const { phone, net } = await newPhone(), was = await where("wallet"), to = was === "bag" ? "office" : "bag";
    net.lose = "crash";
    const id = await phone.do({ kind: "seen", item: "wallet", place: to });
    for (let i = 0; i < 6; i++) await phone.sync();
    expect(await where("wallet")).toBe(to);
    net.lose = null;
    await phone.do({ kind: "undo", of: id });
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await where("wallet")).toBe(was);
  });
});

describe("SC-061-04 undo, wherever the change is", () => {
  it("forgets what was never tried", async () => {
    const { phone, net } = await newPhone();
    net.lose = "request";
    const id = await phone.do({ kind: "seen", item: "wallet", place: "office" });
    expect(phone.state.ops[0]!.request).toBeUndefined();
    await phone.do({ kind: "undo", of: id });
    expect(phone.state.ops).toEqual([]);
  });
  it("shows it as it was at once, also when the computer has it and is away", async () => {
    const { phone, net } = await newPhone(), was = phone.state.items.wallet!.last_seen!, to = was.location === "bag" ? "office" : "bag";
    const id = await phone.do({ kind: "seen", item: "wallet", place: to });
    const added = await phone.do({ kind: "add", name: "Whistle", place: "bag" });
    await phone.sync();
    expect(phone.state).toMatchObject({ ops: [], items: { wallet: { last_seen: { location: to } }, whistle: { name: "Whistle" } } });
    net.lose = "request";
    await phone.do({ kind: "undo", of: id });
    await phone.do({ kind: "undo", of: added });
    expect(phone.state.items.wallet!.last_seen).toEqual(was);
    expect(phone.state.items.whistle).toBeUndefined();
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(phone.state.items.wallet!.last_seen!.location).toBe(was.location);
  });
  it("of something that's refused meanwhile leaves nothing to do", async () => {
    const { phone, net } = await newPhone();
    net.lose = "request";
    const id = await phone.do({ kind: "seen", item: "wallet", place: "no-such-place" });
    await phone.sync();
    await phone.do({ kind: "undo", of: id });
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
  });
});

describe("SC-061-05 a new thing, on a screen that stays open", () => {
  it("can still be moved by its first name after the computer has it, and after a restart", async () => {
    const { phone, reopen } = await newPhone();
    const id = `new:${await phone.do({ kind: "add", name: "Gizmo", place: "bag" })}`;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    const later = await reopen();
    await later.do({ kind: "seen", item: id, place: "office" });
    await later.sync();
    expect(later.state.ops).toEqual([]);
    expect(await where("gizmo")).toBe("office");
  });
  it("is known after a lost answer and a squash", async () => {
    const { phone, net } = await newPhone();
    net.lose = "answer";
    const id = await phone.do({ kind: "add", name: "Yoyo", place: "bag" });
    await phone.sync();
    await phone.do({ kind: "seen", item: `new:${id}`, place: "office" });
    await phone.sync();
    expect(await where("yoyo")).toBe("bag");
    await computer.api("POST", "/api/storage/archive", { squash: true });
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await where("yoyo")).toBe("office");
  }, 30_000);
});

describe("SC-061-08 leaving, and pairing again", () => {
  it("sends nothing after you left, and Undo does nothing any more", async () => {
    const { phone, net, store } = await newPhone();
    net.lose = "request";
    const id = await phone.do({ kind: "seen", item: "wallet", place: "bag" });
    await phone.sync();
    net.lose = null;
    let left: Promise<void> | undefined;
    net.before = (path) => { if (path === "/api/sightings" && !left) left = phone.leave(); };
    await phone.sync();
    await left;
    expect([...store.kept.keys()]).toEqual([]);
    expect(phone.state).toMatchObject({ computer: null, copy: null, ops: [], items: {} });
    await expect(phone.do({ kind: "undo", of: id })).rejects.toThrow();
  });
  it("goes on at once when you pair again, or the network comes back, during a try that fails", async () => {
    const { phone, net, secrets } = await newPhone(), paired = JSON.parse(secrets.kept.get("computer")!);
    let go = () => undefined as void, first = true;
    net.before = () => { if (first) { first = false; return new Promise<void>((_, no) => { go = () => no(new TypeError("lost")); }); } };
    const old = phone.sync();
    await new Promise((r) => setTimeout(r, 50));
    await phone.leave();
    const again = phone.use(paired);
    await new Promise((r) => setTimeout(r, 50));
    go();
    await Promise.all([old, again]);
    expect(phone.state.problem).toBeNull();
    expect(Object.keys(phone.state.items).length).toBeGreaterThan(20);
  });
});

/** And what a second look found. */
describe("SC-061-04 undo of an edit", () => {
  it.each(["never sent", "answer lost", "saved"])("gives the notes back (%s)", async (how) => {
    const { phone, net } = await newPhone();
    await computer.api("PATCH", "/api/items/wallet", { notes: "old" });
    await phone.sync();
    net.lose = how === "never sent" ? "request" : how === "answer lost" ? "answer" : null;
    const id = await phone.do({ kind: "edit", item: "wallet", fields: { notes: "new" }, was: { notes: "old" } });
    if (how !== "never sent") await phone.sync();
    await phone.do({ kind: "undo", of: id });
    expect(phone.state.items.wallet!.notes).toBe("old");
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect((await computer.api("GET", "/api/items/wallet")).notes).toBe("old");
  });
  it("can be tried again when the undo itself went wrong", async () => {
    const { phone, net } = await newPhone(), was = await where("wallet"), to = was === "bag" ? "office" : "bag";
    net.lose = "answer";
    const id = await phone.do({ kind: "seen", item: "wallet", place: to });
    await phone.sync();
    net.before = (path) => { net.lose = path.endsWith("/undo") ? "request-crash" : null; };
    const undo = await phone.do({ kind: "undo", of: id });
    for (let i = 0; i < 6; i++) await phone.sync();
    expect(phone.state.ops.find((o) => o.id === undo)).toMatchObject({ state: "refused", unsure: true });
    net.before = null;
    net.lose = "request";
    await phone.retry(undo);
    await phone.sync();
    expect(phone.state.ops.some((o) => o.id === undo)).toBe(true);
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(await where("wallet")).toBe(was);
  });
});

describe("SC-061-08 two things at once", () => {
  it("opening twice reads once, and leaving while pairing leaves", async () => {
    const { net, store, secrets } = await newPhone(), paired = JSON.parse(secrets.kept.get("computer")!);
    const twice = new Phone(store, secrets, newId, net.fetch);
    const one = twice.open(), two = twice.open();
    expect(one).toBe(two);
    await one;
    const using = twice.use(paired), leaving = twice.leave();
    await Promise.all([using, leaving]);
    expect(twice.state).toMatchObject({ computer: null, copy: null });
    expect([...store.kept.keys(), ...secrets.kept.keys()]).toEqual([]);
  });
});
