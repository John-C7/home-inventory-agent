import { describe, expect, it } from "vitest";
import { Gate } from "./gate";

const SCENARIO = "SC-028-17";

describe(`${SCENARIO} a double tap makes one write`, () => {
  it("skips a second run while the first is in flight, and allows one after", async () => {
    const gate = new Gate();
    let calls = 0;
    let release: () => void = () => {};
    const slow = () => new Promise<number>((resolve) => { calls += 1; release = () => resolve(calls); });
    const first = gate.run("seen:keys", slow);
    const second = await gate.run("seen:keys", slow);
    expect(second).toBeUndefined();
    expect(gate.has("seen:keys")).toBe(true);
    expect(await gate.run("seen:wallet", async () => "other")).toBe("other");   // other buttons still work
    release();
    expect(await first).toBe(1);
    expect(gate.has("seen:keys")).toBe(false);
    const third = gate.run("seen:keys", slow);
    release();
    expect(await third).toBe(2);
    expect(calls).toBe(2);
  });

  it("frees the key when the write fails", async () => {
    const gate = new Gate();
    await expect(gate.run("check", async () => { throw new Error("offline"); })).rejects.toThrow("offline");
    expect(gate.has("check")).toBe(false);
  });
});
