import fs from "node:fs";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { pair } from "../src/core/client";
import { inCollections } from "../src/core/collections";
import { HERE, keepsProducts } from "../src/core/copy";
import { OLDER, Phone, recent } from "../src/core/phone";
import { type Files, Pictures } from "../src/core/pictures";
import { fromFirstVersion, fromRows, toRows } from "../src/core/rows";
import { emptyHome, guess } from "../src/core/start";
import type { Item, Op } from "../src/core/types";
import { type Computer, Memory, network, startComputer } from "./computer";

/** Spec 064, against the real backend. */
let computer: Computer;
beforeAll(async () => { computer = await startComputer(); }, 60_000);
afterAll(() => computer.end());

let n = 0;
const newId = () => `offline-operation-${String(++n).padStart(6, "0")}`;
/** A red shirt on a wall, drawn: enough to cut out. */
const PHOTO = fs.readFileSync(path.resolve(__dirname, "tee.jpg"));

/** Another picture: a blue disc. */
const other = async () => Buffer.from("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABQODxIPDRQSEBIXFRQYHjIhHhwcHj0sLiQySUBMS0dARkVQWnNiUFVtVkVGZIhlbXd7gYKBTmCNl4x9lnN+gXz/2wBDARUXFx4aHjshITt8U0ZTfHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHz/wAARCAB4AHgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDs6KKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiisa/8RW1q/lwL9oYYyVYBR+POTVRi5bCclHc2aK4ubX9QlLYmEasMbUUDH0PX9aqf2he/8/lx/wB/W/xrVUJGTrI7+iuIh1zUIQoFwXVTnDgNn6nr+tbVj4lhmdY7qPyWOBvByuff0H51MqMkNVYs3aKRWV1DIQysMgg5BFLWRqFFFFABRRRQAUUUUAFFFY3iS+a1s1hj4afKk4zhe/48j9aqMeZ2FJ8quUNd1vzt1rZt+76SSD+L2Ht/P6dcCiiu6MVFWRxSk5O7CiiiqJCiiigDX0TWWsWEE5LWzH6mM+o9vb/J69WV1DIQysMgg5BFec10vha+Z1eyfkIN6HHQZ5B/E/zrnrU/tI6KU/ss6KiiiuU6AooooAKKKKACuL8QzGXV5RvDLGAi47ccj8ya7SuA1L/kJXX/AF2f/wBCNb0F7xjWehXooorrOUKKKKACiiigAq1pkxg1K2kDhAJAGY9ADwf0JqrRSaurDTs7no9FFFecd4UUUUAFFFFABXEa9CIdXnCoVViHGe+RyfzzXb1heKLJpreO5iXLRZD4HO31+g/qa1oytIyqq8TlaKKK7TkCiiigAooooAKnsIRcX1vEULq0gDAemef0qCuh8LWTeY95IuEA2xkjqe5H06fiaicuWNy4LmdjpqKKK4DtCiiigAooooAKRlV1KuAysMEEZBFLRQBx+t6M1ixngBa2Y/Uxn0Pt7/5ORXozKrqVcBlYYIIyCK56/wDDId99i6xg4zG5OB7g8n8K6qdbpI550usTmqKtTabewFvMtpQFGWYLlQPqOKq1umnsYNNBRU8NjdXAUw28rqxwGCnb6delbVj4Zfer3rqEGCY0OSfYnt+GamU4x3KUHLYztI0qTUpcnKQKfnf+g9/5V2cMMdvEsUKBEUYAFEMMdvEsUKBEUYAFSVyTm5s6oQUUFFFFZlhRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAf/Z", "base64");

class Folder implements Files {
  taken = new Map<string, Buffer>();
  got = new Map<string, Buffer>();
  asked: string[] = [];
  /** The next picture taken, when it has to be another one. */
  next: Buffer | null = null;
  constructor(private go: typeof fetch) {}
  take = async () => { const name = `p${++n}.jpg`; this.taken.set(name, this.next ?? PHOTO); return name; };
  part = async (name: string) => { const b = this.taken.get(name); return b ? new File([new Uint8Array(b)], name, { type: "image/jpeg" }) : null; };
  kept = async () => [...this.taken.keys()];
  drop = async (name: string) => { this.taken.delete(name); };
  seen = async () => [...this.got.keys()];
  fetch = async (sha: string, url: string, headers: Record<string, string>) => {
    this.asked.push(sha);
    const r = await this.go(url, { headers });
    if (r.ok) this.got.set(sha, Buffer.from("x"));
    return r.ok;
  };
  forget = async (shas: string[]) => shas.forEach((s) => this.got.delete(s));
  uri = (where: "taken" | "seen", name: string) => `file:///${where}/${name}`;
  clear = async () => { this.taken.clear(); this.got.clear(); };
}

async function fresh() {
  const net = network(), store = new Memory(), secrets = new Memory(), files = new Folder(net.fetch);
  const open = async () => { const pictures = new Pictures(files), p = new Phone(store, secrets, newId, net.fetch, undefined, files, pictures); await p.open(); return Object.assign(p, { pictures_: pictures }); };
  return { net, store, secrets, files, open, phone: await open() };
}
const join = async (phone: Phone, net: ReturnType<typeof network>, lose: "answer" | null = null) => {
  for (const d of (await computer.api("GET", "/api/devices")).devices) await computer.api("DELETE", `/api/devices/${d.id}`);
  const { code } = await computer.api("POST", "/api/devices/code"), paired = await pair(computer.address, code, "Pixel", net.fetch);
  if (!("computer" in paired)) throw new Error(paired.problem);
  net.lose = lose;
  await phone.use(paired.computer);
  net.lose = null;
};
const named = (phone: Phone, name: string) => Object.values(phone.state.items).find((i) => i.name === name)!;
const place = (phone: Phone, name: string) => phone.state.places.find((p) => p.name === name)!;

describe("SC-064-01 SC-064-02 without a computer", () => {
  it("SC-064-01: a home begins on the phone, with rooms, and nothing is sent anywhere", async () => {
    const { phone, net } = await fresh();
    expect(phone.state).toMatchObject({ ready: true, copy: null, local: false });
    await phone.begin(["Hall", "Study"]);
    expect(phone.state.local).toBe(true);
    expect(place(phone, "Shoe rack")).toMatchObject({ phrase: "Shoe rack, Hall", path: ["Home", "Hall", "Shoe rack"] });
    await phone.sync();
    expect(phone.state.problem).toBeNull();
    expect(net.sent).toEqual([]);
  });

  it("SC-064-02: add, move, edit, undo and remove, and all of it is there after closing", async () => {
    const { phone, net, open } = await fresh();
    await phone.begin(["Hall"]);
    const shelf = await phone.do({ kind: "place", name: "Shelf 2", is: "zone", parent: place(phone, "Hall").id });
    const boots = await phone.do({ kind: "add", name: "Brown boots", place: `new:${shelf}` });
    expect(named(phone, "Brown boots")).toMatchObject({ category: "footwear", last_seen: { location: `new:${shelf}` } });
    expect(inCollections(Object.values(phone.state.items), phone.state.copy!.categories).shoes.map((i) => i.name)).toEqual(["Brown boots"]);
    const moved = await phone.do({ kind: "seen", item: `new:${boots}`, place: place(phone, "Shoe rack").id });
    expect(named(phone, "Brown boots").last_seen!.location).toBe(place(phone, "Shoe rack").id);
    await phone.do({ kind: "undo", of: moved });
    expect(named(phone, "Brown boots").last_seen!.location).toBe(`new:${shelf}`);
    await phone.do({ kind: "edit", item: `new:${boots}`, fields: { notes: "size 43" }, was: { notes: "" } });
    const pen = await phone.do({ kind: "add", name: "Pen", place: null });
    await phone.do({ kind: "edit", item: `new:${pen}`, fields: { archived: true }, was: {} });
    const later = await open();
    expect(named(later, "Brown boots")).toMatchObject({ notes: "size 43", last_seen: { location: `new:${shelf}` } });
    expect(named(later, "Pen").archived).toBe(true);
    expect(later.state.places).toEqual(phone.state.places);
    expect(net.sent).toEqual([]);
  });

  it("SC-064-02: a thing moved every day doesn't fill the phone, and a place that's undone leaves its things", async () => {
    const { phone } = await fresh();
    await phone.begin(["Hall"]);
    const keys = await phone.do({ kind: "add", name: "Keys", place: null }), a = place(phone, "Shoe rack").id, b = place(phone, "Entry table").id;
    for (let i = 0; i < 60; i++) await phone.do({ kind: "seen", item: `new:${keys}`, place: i % 2 ? a : b });
    expect(phone.state.ops.filter((o) => o.change.kind === "seen")).toHaveLength(20);
    expect(named(phone, "Keys").last_seen!.location).toBe(a);
    const box = await phone.do({ kind: "place", name: "Box", is: "zone", parent: place(phone, "Hall").id });
    await phone.do({ kind: "add", name: "Torch", place: `new:${box}` });
    await phone.do({ kind: "undo", of: box });
    expect(place(phone, "Box")).toBeUndefined();
    expect(named(phone, "Torch").last_seen).toBeNull();
  });
});

describe("SC-064-03 joining a computer later", () => {
  it("SC-064-03: sends the whole home once, and a room that's there already stays one", async () => {
    const { phone, net, open } = await fresh();
    await phone.begin(["Hall", "Study"]);                                            // the sample home has a Hall with a Shoe rack
    await phone.do({ kind: "add", name: "Climbing shoes", place: place(phone, "Shoe rack").id });
    const lamp = await phone.do({ kind: "add", name: "Attic lamp", place: place(phone, "Drawer").id, collection: "desk", color: "red" });
    await phone.do({ kind: "seen", item: `new:${lamp}`, place: place(phone, "Desk").id });
    await join(phone, net, "answer");
    // The answer to each change is lost once, one after the other: nothing may be saved twice.
    let later = phone;
    for (let left = Infinity; later.state.ops.some((o) => o.state === "waiting") && left > 0;) {
      left = left === Infinity ? 40 : left - 1;
      net.lose = "answer";
      await later.sync();
      net.lose = null;
      net.only = 1;                                                                    // that one gets through now, and no other
      later = await open();
      await later.sync();
      net.only = null;
    }
    await later.sync();
    expect(later.state).toMatchObject({ local: false, problem: null, ops: [] });
    const halls = later.state.places.filter((p) => p.name === "Hall"), shoes = named(later, "Climbing shoes");
    expect(halls).toHaveLength(1);
    expect(shoes).toMatchObject({ category: "footwear", last_seen: { location: later.state.places.find((p) => p.name === "Shoe rack")!.id } });
    expect(Object.values(later.state.items).filter((i) => i.name === "Climbing shoes")).toHaveLength(1);
    const there = await computer.api("GET", `/api/items/${named(later, "Attic lamp").id}`);
    expect(there).toMatchObject({ collection: "desk", color: "red" });
    expect(later.state.places.find((p) => p.id === there.last_seen.location)!.path).toEqual(["Home", "Study", "Desk"]);
  });
});

describe("SC-064-04 how it's kept", () => {
  it("SC-064-04: a move writes a few small rows and not the home, and the copy and the outbox change together", async () => {
    const { phone, net, store } = await fresh();
    await join(phone, net);
    net.lose = "request";
    store.wrote = { rows: 0, bytes: 0 };
    await phone.do({ kind: "seen", item: "wallet", place: "office" });
    expect(store.wrote.rows).toBeLessThanOrEqual(2);
    expect(store.wrote.bytes).toBeLessThan(700);
    net.lose = null;
    store.fails = "set";
    await phone.sync();
    expect(phone.state.problem).toMatch(/storage full/);
    const kept = fromRows(Object.fromEntries(store.kept)).kept;
    expect(kept.ops).toHaveLength(1);
    store.fails = null;
    await phone.sync();
    expect(fromRows(Object.fromEntries(store.kept)).kept).toMatchObject({ ops: [], copy: { head: phone.state.copy!.head } });
  });
  it("SC-064-04: a broken row of the copy is fetched again", async () => {
    const { phone, net, store, open } = await fresh();
    await join(phone, net);
    store.kept.set("item:wallet", "{half");
    await open();
    const later = await open();
    expect(later.state.items.wallet).toBeUndefined();
    await later.sync();
    expect(later.state.items.wallet!.name).toBe("Wallet");
  });
  it("SC-064-09: what the first version of the app kept is taken over", () => {
    const copy = { ...emptyHome(new Date(0)), head: "abc", items: { a: { id: "a", name: "A" } as Item } };
    const op = { id: "x", change: { kind: "seen", item: "a", place: "home" }, at: "2026-12-29T00:00:00Z", state: "waiting" };
    const rows = fromFirstVersion(JSON.stringify(copy), JSON.stringify({ ops: [op], ids: { q: "z" }, behind: 5 }), '"2026-12-30T00:00:00Z"');
    expect(fromRows(rows).kept).toMatchObject({ ops: [op], ids: { q: "z" }, behind: 5, copy: { head: "abc", syncedAt: "2026-12-30T00:00:00Z", items: copy.items } });
    expect(fromFirstVersion(null, null, null)).toEqual({});
  });
  it("writes and reads the same", () => {
    const kept = { ops: [], ids: {}, behind: 0, copy: { ...emptyHome(new Date(0)), head: "h", shape: 2 } };
    expect(fromRows(Object.fromEntries([...toRows(kept)].map(([k, v]) => [k, JSON.stringify(v)]))).kept).toEqual(kept);
  });
});

describe("SC-064-05 photos", () => {
  it("SC-064-05: one taken offline is shown at once, sent later with its cut-out, and Undo gives the old one back", async () => {
    const { phone, net, files, open } = await fresh();
    await join(phone, net);
    net.lose = "request";
    const tee = await phone.do({ kind: "add", name: "Red tee", place: null });
    const file = await files.take();
    await phone.do({ kind: "photo", item: `new:${tee}`, file });
    expect(named(phone, "Red tee").photo).toBe(HERE + file);
    expect(phone.pictures_.uri(HERE + file)).toBe(`file:///taken/${file}`);
    const later = await open();                                                      // the app was closed before there was a network
    net.lose = null;
    await later.sync();
    expect(later.state.ops).toEqual([]);
    const item = await computer.api("GET", `/api/items/${named(later, "Red tee").id}`);
    expect(item.photo).toMatch(/^[0-9a-f]{64}$/);
    expect(item.cutout).toMatch(/^[0-9a-f]{64}$/);
    expect(files.taken.size).toBe(0);
    const second = await files.take(), op = await later.do({ kind: "photo", item: "wallet", file: second });
    await later.sync();
    expect((await computer.api("GET", "/api/items/wallet")).photo).toBeTruthy();
    await later.do({ kind: "undo", of: op });
    await later.sync();
    expect((await computer.api("GET", "/api/items/wallet")).photo).toBeNull();
  });
  it("SC-064-05: a picture that's gone, or isn't one, is told and holds nothing up", async () => {
    const { phone, net, files } = await fresh();
    await join(phone, net);
    files.taken.set("text.jpg", Buffer.from("not a picture"));
    await phone.do({ kind: "photo", item: "wallet", file: "gone.jpg" });
    await phone.do({ kind: "photo", item: "passport", file: "text.jpg" });
    await phone.do({ kind: "seen", item: "wallet", place: "bag" });
    await phone.sync();
    expect(phone.state.ops.map((o) => [o.change.kind, o.state])).toEqual([["photo", "refused"], ["photo", "refused"]]);
    expect((await computer.api("GET", "/api/items/wallet")).last_seen.location).toBe("bag");
    await phone.dismiss(phone.state.ops[1]!.id);
    expect(files.taken.size).toBe(0);
  });
  it("SC-064-06: pictures are fetched once and are there without the computer", async () => {
    const { phone, net, files, open } = await fresh();
    await join(phone, net);
    const file = await files.take();
    await phone.do({ kind: "photo", item: "navy-polo", file });
    await phone.sync();
    const shown = phone.state.items["navy-polo"]!.picture!;
    await expect.poll(() => phone.pictures_.uri(shown)).toBe(`file:///seen/${shown}`);
    await phone.sync();
    net.lose = "request";
    const later = await open();
    expect(later.pictures_.uri(shown)).toBe(`file:///seen/${shown}`);
    expect(files.asked.filter((s) => s === shown)).toHaveLength(1);
    net.lose = null;
    const wearing = Object.values(later.state.items).filter((i) => i.picture === shown).map((i) => i.id);      // the red tee may have the same photo
    for (const item of wearing) await later.do({ kind: "edit", item, fields: { archived: true }, was: {} });
    await later.sync();
    await expect.poll(() => files.got.has(shown)).toBe(false);
    await computer.api("PATCH", "/api/items/navy-polo", { archived: false });
  });
});

it("SC-064-07: after an update of the computer that tells more, everything is asked for once", async () => {
  const { phone, net } = await fresh();
  await join(phone, net);
  (phone.state.copy as { shape: number }).shape = 1;
  net.sent.length = 0;
  await phone.sync();
  await phone.sync();
  expect(net.sent.filter((s) => s.path === "/api/changes")).toHaveLength(3);
  expect(phone.state.copy!.shape).toBe(3);
});

it("SC-064-08: the drawings and colours are the dashboard's, and a name says what kind of thing it is", () => {
  for (const f of ["colours.ts", "garmentArt.ts", "thingArt.ts"]) {
    const read = (dir: string) => fs.readFileSync(path.resolve(__dirname, dir, f), "utf8");
    expect(read("../src/art"), f).toBe(read("../../web/src/lib"));
  }
  expect(["Black jeans", "USB-C charger", "Running shoes", "Apple Watch", "Zorb"].map(guess)).toEqual(["bottoms", "chargers-cables", "footwear", "wearables", "other"]);
});

describe("SC-064-04 what goes wrong takes nothing along", () => {
  it("SC-064-12: a home that's only here comes through a row that can't be read", async () => {
    const { phone, store, open } = await fresh();
    await phone.begin(["Hall"]);
    await phone.do({ kind: "add", name: "Torch", place: place(phone, "Shoe rack").id });
    let at = "Shoe rack";
    for (const row of ["places", "here", "copy"]) {
      store.kept.set(row, "{half");
      await open();                                                                    // opened and closed, and nothing done
      const later = await open();
      expect(later.state).toMatchObject({ local: true, unpaired: false });
      expect(named(later, "Torch").last_seen!.location).toBe(place(later, at).id);
      at = at === "Shoe rack" ? "Entry table" : "Shoe rack";
      await later.do({ kind: "seen", item: named(later, "Torch").id, place: place(later, at).id });
    }
    const last = await open();
    expect(named(last, "Torch").last_seen!.location).toBe(place(last, at).id);
    expect(last.state.aside).toBe(3);
  });
  it("SC-064-09: a first version that's half unreadable brings the other half, and keeps what it couldn't read", () => {
    const op = { id: "x", change: { kind: "seen", item: "a", place: "home" }, at: "2026-12-29T00:00:00Z", state: "waiting" };
    const rows = fromFirstVersion("{half", JSON.stringify({ ops: [op], ids: {}, behind: 0 }), null);
    expect(fromRows(rows).kept.ops).toEqual([op]);
    expect(rows["unreadable:first.copy"]).toBe("{half");
  });
  it("SC-064-11: a copy without its key is a phone to pair again, not a home that began here", async () => {
    const { phone, net, secrets, open } = await fresh();
    await join(phone, net);
    await secrets.remove("computer");
    const later = await open();
    expect(later.state).toMatchObject({ local: false, unpaired: true, computer: null });
    expect(later.state.items.wallet).toBeTruthy();
  });
  it("SC-064-12: a refused place leaves its things, and everything about them goes on", async () => {
    const { phone, net } = await fresh();
    await join(phone, net);
    net.lose = "request";
    const loft = await phone.do({ kind: "place", name: "Loft", is: "room", parent: "not-there" });
    const chest = await phone.do({ kind: "place", name: "Chest", is: "zone", parent: `new:${loft}` });
    const kite = await phone.do({ kind: "add", name: "Kite", place: `new:${chest}` });
    await phone.do({ kind: "edit", item: `new:${kite}`, fields: { notes: "red" }, was: { notes: "" } });
    net.lose = null;
    await phone.sync();
    expect(phone.state.ops.map((o) => o.state)).toEqual(["refused", "refused", "refused", "refused"]);
    await phone.retry(loft);                                                          // all the way down
    await phone.sync();
    expect(phone.state.ops.map((o) => o.state)).toEqual(["refused", "refused", "refused", "refused"]);
    await phone.dismiss(loft);
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(named(phone, "Kite")).toMatchObject({ notes: "red", last_seen: null });
  });
  it("SC-064-02: a place made here can be taken back after the computer has it", async () => {
    const { phone, net } = await fresh();
    await join(phone, net);
    const id = await phone.do({ kind: "place", name: "Cellar", is: "room", parent: "home" });
    await phone.sync();
    expect(place(phone, "Cellar")).toBeTruthy();
    await phone.do({ kind: "undo", of: id });
    await phone.sync();
    expect(place(phone, "Cellar")).toBeUndefined();
    expect(phone.state.ops).toEqual([]);
  });
});

describe("SC-064-05 photos that go wrong", () => {
  it("SC-064-12: one the computer chokes on is sent as it is, and after five tries it's put aside", async () => {
    const { phone, net, files } = await fresh();
    await join(phone, net);
    net.crash = /digitise/;
    await phone.do({ kind: "photo", item: "navy-polo", file: await files.take() });
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(phone.state.items["navy-polo"]!.photo).toMatch(/^[0-9a-f]{64}$/);
    net.crash = /digitise|photos/;
    await phone.do({ kind: "photo", item: "navy-polo", file: await files.take() });
    await phone.do({ kind: "seen", item: "wallet", place: "office" });
    for (let i = 0; i < 6; i++) await phone.sync();
    expect(phone.state.ops.map((o) => [o.change.kind, o.state, o.unsure])).toEqual([["photo", "refused", true]]);
    expect((await computer.api("GET", "/api/items/wallet")).last_seen.location).toBe("office");
    net.crash = null;
    await phone.retry(phone.state.ops[0]!.id);
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
  });
  it("SC-064-05: undoing the second of two photos gives the first one back", async () => {
    const { phone, net, files } = await fresh();
    await join(phone, net);
    net.lose = "request";
    await phone.do({ kind: "photo", item: "wallet", file: await files.take() });
    files.next = await other();
    const second = await phone.do({ kind: "photo", item: "wallet", file: await files.take() });
    net.lose = null;
    await phone.sync();
    const after = phone.state.items.wallet!.photo;
    await phone.do({ kind: "undo", of: second });
    await phone.sync();
    expect(phone.state.ops).toEqual([]);
    expect(phone.state.items.wallet!.photo).toMatch(/^[0-9a-f]{64}$/);
    expect(phone.state.items.wallet!.photo).not.toBe(after);
    await computer.api("PATCH", "/api/items/wallet", { photo: null });
  });
  it("SC-064-06: one the computer lost doesn't stop the others, and nothing arrives after you left", async () => {
    const files = new Folder((async () => { throw new Error("unused"); }) as never), pictures = new Pictures(files);
    const things = Array.from({ length: 12 }, (_, i) => ({ id: `t${i}`, photo: `sha${i}`, archived: false }) as Item);
    const client = { picture: (sha: string) => ({ url: sha, headers: {} }), call: async () => ({ type: "ok", status: 200, body: {} }) };
    files.fetch = async (sha) => { files.asked.push(sha); if (Number(sha.slice(3)) < 4) return false; files.got.set(sha, PHOTO); return true; };
    await pictures.follow(things, client as never);
    expect(files.got.size).toBe(8);
    for (let i = 0; i < 5; i++) await pictures.follow(things, client as never);
    expect(files.asked.filter((s) => s === "sha0")).toHaveLength(3);                  // and it isn't asked for for ever
    await pictures.clear();
    let go = () => undefined as void;
    files.asked = [];
    files.fetch = async (sha) => { files.asked.push(sha); await new Promise<void>((r) => { const was = go; go = () => { was(); r(); }; }); files.got.set(sha, PHOTO); return true; };
    const round = pictures.follow(things, client as never);
    await expect.poll(() => files.asked.length).toBe(4);
    await pictures.clear();
    go();
    await round;
    expect(files.asked).toHaveLength(4);
    expect(files.got.size).toBe(0);
  });
  it("SC-064-05: a picture that no change names is swept away on opening", async () => {
    const { phone, files, store, open } = await fresh();
    await phone.begin(["Hall"]);
    const id = await phone.do({ kind: "add", name: "Cap", place: null }), used = await files.take();
    await phone.do({ kind: "photo", item: `new:${id}`, file: used });
    await files.take();
    await open();
    expect([...files.taken.keys()]).toEqual([used]);
    store.kept.set([...store.kept.keys()].find((k) => k.startsWith("op:") && store.kept.get(k)!.includes(used))!, "{half");
    for (let i = 0; i < 3; i++) await open();
    expect([...files.taken.keys()]).toEqual([used]);                                 // it may be the only one there is
  });
});

it("SC-064-03: what you added keeps its new name until the copy has it, however much there was", async () => {
  const ops = Array.from({ length: 230 }, (_, i) => ({ id: `op${i}`, change: { kind: "add", name: `T${i}`, place: null }, at: "2026-12-31T00:00:00Z", state: "saved" }) as Op);
  const ids = Object.fromEntries(ops.map((o) => [o.id, `t-${o.id}`]));
  expect(Object.keys(recent(ids, ops))).toHaveLength(230);
  expect(Object.keys(recent(ids, []))).toHaveLength(200);
});

describe("SC-067-09 product details without a network", () => {
  const samba = "https://www.adidas.co.uk/samba";
  it("go along with a new thing, change later, and reach the computer once", async () => {
    const { phone, net } = await fresh();
    await phone.begin(["Hall"]);
    const id = await phone.do({ kind: "add", name: "Suede trainers", place: null, brand: "Adidas", product: { code: "B75806" } });
    const item = () => Object.values(phone.state.items).find((i) => i.name === "Suede trainers")!;
    expect(item()).toMatchObject({ brand: "Adidas", product: { code: "B75806" } });
    await phone.do({ kind: "edit", item: `new:${id}`, fields: { model: "Samba OG", product: { code: "B75806", links: [{ url: samba }] } }, was: { model: null, product: { code: "B75806" } } });
    expect(item()).toMatchObject({ model: "Samba OG", product: { links: [{ url: samba }] } });
    await join(phone, net, "answer");                                                  // every answer gets lost once
    net.lose = null;
    await phone.sync();
    await phone.sync();
    const there = (await computer.api("GET", "/api/items")).filter((i: Item) => i.name === "Suede trainers");
    expect(there).toHaveLength(1);
    expect(there[0]).toMatchObject({ brand: "Adidas", model: "Samba OG", product: { code: "B75806", links: [{ url: samba }] } });
    expect(item().product).toEqual(there[0].product);
    expect(phone.state.ops.filter((o) => o.state === "refused")).toEqual([]);
    // An edit on what the computer now says is no clash, and nothing is left of it when it's taken away.
    await phone.do({ kind: "edit", item: item().id, fields: { product: null }, was: { product: item().product } });
    await phone.sync();
    expect((await computer.api("GET", `/api/items/${there[0].id}`)).product).toBeNull();
  });
  it("are undone, also when there was nothing before, and wait for a computer that can keep them", async () => {
    const { phone, net } = await fresh();
    await phone.begin(["Hall"]);
    const id = await phone.do({ kind: "add", name: "Canvas trainers", place: null });
    await join(phone, net);
    await phone.sync();
    const item = () => Object.values(phone.state.items).find((i) => i.name === "Canvas trainers")!;
    const edit = await phone.do({ kind: "edit", item: `new:${id}`, fields: { product: { links: [{ url: samba }] } }, was: { product: null } });
    await phone.sync();
    expect((await computer.api("GET", `/api/items/${item().id}`)).product).toEqual({ links: [{ url: samba }] });
    await phone.do({ kind: "undo", of: edit });
    await phone.sync();
    expect((await computer.api("GET", `/api/items/${item().id}`)).product).toBeNull();
    expect(phone.state.ops.filter((o) => o.state === "refused")).toEqual([]);

    // An older computer doesn't say what its copy holds.
    const client = (phone as unknown as { client: { call: (...a: string[]) => Promise<{ body?: { shape?: number } }> } }).client, call = client.call.bind(client);
    client.call = async (...a) => { const r = await call(...a); if (a[1] === "/api/health" && r.body) delete r.body.shape; return r; };
    await phone.do({ kind: "edit", item: item().id, fields: { product: { code: "7" } }, was: { product: null } });
    await phone.sync();
    expect(phone.state.problem).toBe(OLDER);
    expect(phone.state.ops).toMatchObject([{ state: "waiting" }]);
    client.call = call;
    await phone.sync();
    expect((await computer.api("GET", `/api/items/${item().id}`)).product).toEqual({ code: "7" });
  });
  it("aren't offered with a computer that doesn't keep them", () => {
    const copy = emptyHome(new Date());
    expect([keepsProducts(copy), keepsProducts({ ...copy, here: false, shape: 2 }), keepsProducts({ ...copy, here: false, shape: 3 }), keepsProducts(null)]).toEqual([true, false, true, false]);
  });
});

it("SC-067-02 and 10: addresses and what's shared are read and written as on the dashboard", () => {
  const read = (f: string) => fs.readFileSync(path.resolve(__dirname, f), "utf8");
  expect(read("../src/core/product.ts")).toBe(read("../../web/src/lib/product.ts"));
});
