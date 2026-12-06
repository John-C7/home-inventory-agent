import { describe, expect, it } from "vitest";
import { matchShortcut, noShortcut, type ShortcutState } from "./shortcuts";

const SCENARIO = "SC-027-04";

const body = { tagName: "BODY" };
const input = { tagName: "INPUT", type: "text" };

describe(`${SCENARIO} shortcuts ignore typing contexts`, () => {
  it("l in an input does nothing; on the page it logs", () => {
    expect(matchShortcut({ key: "l", target: input }, noShortcut, 0).action).toBeNull();
    expect(matchShortcut({ key: "l", target: { tagName: "TEXTAREA" } }, noShortcut, 0).action).toBeNull();
    expect(matchShortcut({ key: "l", target: { tagName: "DIV", isContentEditable: true } }, noShortcut, 0).action).toBeNull();
    expect(matchShortcut({ key: "l", target: body }, noShortcut, 0).action).toBe("log");
    expect(matchShortcut({ key: "l", target: { tagName: "INPUT", type: "checkbox" } }, noShortcut, 0).action).toBe("log");
  });

  it("g then t within a second goes to Today; later it doesn't", () => {
    let r = matchShortcut({ key: "g", target: body }, noShortcut, 1000);
    expect(r.action).toBeNull();
    const afterG: ShortcutState = r.state;
    r = matchShortcut({ key: "t", target: body }, afterG, 1900);
    expect(r.action).toBe("go:today");
    expect(matchShortcut({ key: "m", target: body }, afterG, 1500).action).toBe("go:map");
    expect(matchShortcut({ key: "t", target: body }, afterG, 2500).action).toBeNull();
  });

  it("? opens help, Ctrl/⌘+K opens the palette even in a field, and dialogs block single keys", () => {
    expect(matchShortcut({ key: "?", shiftKey: true, target: body }, noShortcut, 0).action).toBe("help");
    expect(matchShortcut({ key: "k", metaKey: true, target: input }, noShortcut, 0).action).toBe("palette");
    expect(matchShortcut({ key: "K", ctrlKey: true, target: body }, noShortcut, 0).action).toBe("palette");
    expect(matchShortcut({ key: "n", target: body }, noShortcut, 0, { modal: true }).action).toBeNull();
    expect(matchShortcut({ key: "z", ctrlKey: true, target: body }, noShortcut, 0).action).toBe("undo");
    expect(matchShortcut({ key: "z", ctrlKey: true, target: input }, noShortcut, 0).action).toBeNull();
    expect(matchShortcut({ key: "l", ctrlKey: true, target: body }, noShortcut, 0).action).toBeNull();
    expect(matchShortcut({ key: "l", repeat: true, target: body }, noShortcut, 0).action).toBeNull();
  });
});
