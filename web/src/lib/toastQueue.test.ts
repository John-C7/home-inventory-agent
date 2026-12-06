import { describe, expect, it } from "vitest";
import {
  dismiss, emptyToasts, expire, MAX_TOASTS, newestUndo, nextExpiry, pause, push, resume, type ToastState,
} from "./toastQueue";

const SCENARIO = "SC-027-01";

const undo = { label: "Undo", run: () => undefined };
const retry = { label: "Try again", run: () => undefined };

describe(`${SCENARIO} toast durations and Undo action`, () => {
  it("an Undo toast lasts 8 s and a plain one 4 s", () => {
    let s = push(emptyToasts, { text: "Used today: Watch", action: undo }, 0);
    s = push(s, { text: "Saved" }, 0);
    expect(expire(s, 3999).toasts).toHaveLength(2);
    expect(expire(s, 4000).toasts.map((t) => t.text)).toEqual(["Used today: Watch"]);
    expect(expire(s, 7999).toasts).toHaveLength(1);
    expect(expire(s, 8000).toasts).toHaveLength(0);
    expect(nextExpiry(s, 1000)).toBe(3000);
  });

  it("an error with Try again stays until it is dismissed; a plain error lasts 8 s", () => {
    let s = push(emptyToasts, { text: "Can't reach lastseen", kind: "error", action: retry }, 0);
    s = push(s, { text: "Name is required", kind: "error" }, 0);
    const later = expire(s, 60 * 60 * 1000);
    expect(later.toasts.map((t) => t.text)).toEqual(["Can't reach lastseen"]);
    expect(nextExpiry(later, 0)).toBeNull();
    expect(dismiss(later, later.toasts[0].id).toasts).toHaveLength(0);
  });

  it("pausing stops the countdown and resuming continues where it stopped", () => {
    let s: ToastState = push(emptyToasts, { text: "Archived Drill", action: undo }, 0);
    const id = s.toasts[0].id;
    s = pause(s, id, 5000);                       // 3 s left
    expect(expire(s, 20_000).toasts).toHaveLength(1);
    expect(nextExpiry(s, 20_000)).toBeNull();
    s = resume(s, id, 20_000);
    expect(expire(s, 22_999).toasts).toHaveLength(1);
    expect(expire(s, 23_000).toasts).toHaveLength(0);
  });

  it("Ctrl/⌘+Z acts on the newest Undo toast, and at most a few toasts are kept", () => {
    let s = push(emptyToasts, { text: "first", action: undo }, 0);
    s = push(s, { text: "second", action: undo }, 1);
    s = push(s, { text: "plain" }, 2);
    expect(newestUndo(s)?.text).toBe("second");
    for (let i = 0; i < 10; i++) s = push(s, { text: `n${i}` }, 3);
    expect(s.toasts).toHaveLength(MAX_TOASTS);
    expect(s.toasts.at(-1)?.text).toBe("n9");
  });
});
