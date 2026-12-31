import fs from "node:fs";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { pair } from "../src/core/client";
import { inCollections } from "../src/core/collections";
import { HERE } from "../src/core/copy";
import { Phone } from "../src/core/phone";
import { type Files, Pictures } from "../src/core/pictures";
import { fromFirstVersion, fromRows, toRows } from "../src/core/rows";
import { emptyHome, guess } from "../src/core/start";
import type { Item } from "../src/core/types";
import { type Computer, Memory, network, startComputer } from "./computer";

/** Spec 064, against the real backend. */
let computer: Computer;
beforeAll(async () => { computer = await startComputer(); }, 60_000);
afterAll(() => computer.end());

let n = 0;
const newId = () => `offline-operation-${String(++n).padStart(6, "0")}`;
/** A red shirt on a wall, drawn: enough to cut out. */
const PHOTO = fs.readFileSync(path.resolve(__dirname, "tee.jpg"));

class Folder implements Files {
  taken = new Map<string, Buffer>();
  got = new Map<string, Buffer>();
  asked: string[] = [];
  constructor(private go: typeof fetch) {}
  take = async () => { const name = `p${++n}.jpg`; this.taken.set(name, PHOTO); return name; };
  part = async (name: string) => { const b = this.taken.get(name); return b ? new File([new Uint8Array(b)], name, { type: "image/jpeg" }) : null; };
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
const join = async (phone: Phone, net: ReturnType<typeof network>) => {
  for (const d of (await computer.api("GET", "/api/devices")).devices) await computer.api("DELETE", `/api/devices/${d.id}`);
  const { code } = await computer.api("POST", "/api/devices/code"), paired = await pair(computer.address, code, "Pixel", net.fetch);
  if (!("computer" in paired)) throw new Error(paired.problem);
  await phone.use(paired.computer);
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
    net.lose = "answer";                                                             // every answer is lost once: nothing may be saved twice
    await join(phone, network() as never).catch(() => undefined);
    net.lose = null;
    const later = await open();
    await join(later, net);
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
    expect(fromFirstVersion("{", null, null)).toEqual({});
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
  expect(phone.state.copy!.shape).toBe(2);
});

it("SC-064-08: the drawings and colours are the dashboard's, and a name says what kind of thing it is", () => {
  for (const f of ["colours.ts", "garmentArt.ts", "thingArt.ts"]) {
    const read = (dir: string) => fs.readFileSync(path.resolve(__dirname, dir, f), "utf8");
    expect(read("../src/art"), f).toBe(read("../../web/src/lib"));
  }
  expect(["Black jeans", "USB-C charger", "Running shoes", "Apple Watch", "Zorb"].map(guess)).toEqual(["bottoms", "chargers-cables", "footwear", "wearables", "other"]);
});
