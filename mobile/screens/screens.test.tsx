import { act, fireEvent, renderRouter, screen, waitFor } from "expo-router/testing-library";
import { type Computer, network, startComputer } from "../test/computer";

/** Spec 061: the screens, by what's on them, against the real backend. */
const mockKept = new Map<string, string>();
jest.mock("../src/ui/storage", () => {
  const make = (p: string) => ({
    get: async (k: string) => mockKept.get(p + k) ?? null,
    set: async (k: string, v: string) => { mockKept.set(p + k, v); },
    remove: async (k: string) => { mockKept.delete(p + k); },
  });
  return { store: make("s:"), secrets: make("k:") };
});
jest.mock("expo-crypto", () => ({ randomUUID: () => jest.requireActual("node:crypto").randomUUID() }));
let mockQr: (e: { data: string }) => void = () => undefined;
jest.mock("expo-camera", () => ({
  useCameraPermissions: () => [{ granted: true }, async () => ({ granted: true })],
  CameraView: (p: { onBarcodeScanned: typeof mockQr }) => { mockQr = p.onBarcodeScanned; return null; },
}));

const ADDRESS = "https://home.tail1.ts.net", net = network(), before = globalThis.fetch;
let computer: Computer;
beforeAll(async () => {
  computer = await startComputer();
  globalThis.fetch = ((url: string, init?: RequestInit) => net.fetch(url.replace(ADDRESS, computer.address), init)) as typeof fetch;
});
afterAll(async () => { globalThis.fetch = before; await computer.end(); });

const press = async (label: string | RegExp) => { await act(async () => { fireEvent.press(screen.getByRole("button", { name: label })); }); };
const wait = globalThis.setTimeout;                 // renderRouter puts a clock in its place that stands still
/** Until the computer has it. */
const until = async (check: () => Promise<boolean>) => {
  for (let i = 0; i < 100; i++) {
    if (await check()) return;
    await act(async () => { await new Promise((r) => wait(r, 100)); });
  }
  throw new Error("it never got there");
};
const seenAt = async (id: string) => (await computer.api("GET", `/api/items/${id}`)).last_seen.location;

it("SC-061-01 to 06: pair, find, log, undo, add and work offline", async () => {
  await renderRouter("./src/app");
  await waitFor(() => expect(screen.getByRole("button", { name: "Scan the code" })).toBeTruthy());       // nothing else without a computer
  await press("Scan the code");
  await act(async () => mockQr({ data: "https://example.com" }));
  expect(screen.getByText(/not lastseen's pairing code/)).toBeTruthy();
  const { code } = await computer.api("POST", "/api/devices/code");
  await act(async () => { mockQr({ data: `${ADDRESS}/#/pair/${code}` }); mockQr({ data: `${ADDRESS}/#/pair/${code}` }); });
  await waitFor(() => expect(screen.getByLabelText("Where did I last see…")).toBeTruthy(), { timeout: 15_000 });
  expect(net.sent.filter((s) => s.path === "/api/devices/pair")).toHaveLength(1);

  // find, with a typing mistake
  await act(async () => { fireEvent.changeText(screen.getByLabelText("Where did I last see…"), "walet"); });
  await press(/^Wallet/);
  expect(screen.getByRole("header", { name: "Wallet" })).toBeTruthy();

  // it's somewhere else: two taps, and Undo
  const was = await seenAt("wallet");
  await press("It's somewhere else");
  await act(async () => { fireEvent.changeText(screen.getByLabelText("Find a place"), "office"); });
  await press(/^Office/);
  await until(async () => await seenAt("wallet") === "office");
  await press("Undo");
  await until(async () => await seenAt("wallet") === was);

  // offline: a new thing, and it says that it waits
  net.lose = "request";
  await press("Add a note");
  await act(async () => { fireEvent.changeText(screen.getByLabelText("Notes"), "brown leather"); });
  await press("Save");
  expect(screen.getByText("brown leather")).toBeTruthy();
  net.lose = null;
  const { phone } = jest.requireActual("../src/ui/phone") as typeof import("../src/ui/phone");
  await act(async () => { await phone.sync(); });
  expect((await computer.api("GET", "/api/items/wallet")).notes).toBe("brown leather");
});

it("SC-061-06: notes that change on the computer while you're writing are a clash, not lost", async () => {
  const { phone } = jest.requireActual("../src/ui/phone") as typeof import("../src/ui/phone");
  await renderRouter("./src/app", { initialUrl: "/item/wallet" });
  await waitFor(() => expect(screen.getByRole("button", { name: "Change" })).toBeTruthy());
  await press("Change");
  await computer.api("PATCH", "/api/items/wallet", { notes: "theirs" });
  await act(async () => { await phone.sync(); });
  await act(async () => { fireEvent.changeText(screen.getByLabelText("Notes"), "mine"); });
  await press("Save");
  await act(async () => { await phone.sync(); });
  expect((await computer.api("GET", "/api/items/wallet")).notes).toBe("theirs");
  expect(phone.state.ops).toMatchObject([{ state: "refused", clashes: { notes: { now: "theirs", yours: "mine" } } }]);
  await act(async () => { await phone.dismiss(phone.state.ops[0]!.id); });
  await computer.api("PATCH", "/api/items/wallet", { notes: "brown leather" });
  await act(async () => { await phone.sync(); });
});

it("SC-061-06: a clash is shown with both versions", async () => {
  const { phone } = jest.requireActual("../src/ui/phone") as typeof import("../src/ui/phone");
  net.lose = "request";
  await act(async () => { await phone.do({ kind: "edit", item: "wallet", fields: { notes: "mine" }, was: { notes: "brown leather" } }); });
  await computer.api("PATCH", "/api/items/wallet", { notes: "theirs" });
  await renderRouter("./src/app", { initialUrl: "/this-phone" });
  await waitFor(() => expect(screen.getByText(/Wallet: notes changed/)).toBeTruthy());
  net.lose = null;
  await act(async () => { await phone.sync(); });
  expect(screen.getByText("Now: “theirs”")).toBeTruthy();
  expect(screen.getByText("Yours: “mine”")).toBeTruthy();
  await press("Keep mine");
  await until(async () => (await computer.api("GET", "/api/items/wallet")).notes === "mine");
  await waitFor(() => expect(screen.getByText(/It has everything you did here/)).toBeTruthy());
  await press("Forget this computer");
  expect(mockKept.size).toBeGreaterThan(0);
  await press("Yes, forget everything here");
  expect([...mockKept.keys()]).toEqual([]);
});
