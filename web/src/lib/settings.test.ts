import { afterEach, describe, expect, it, vi } from "vitest";
import type { Item, JobList, Place, ReminderItem } from "../types";
import {
  agentBriefingCommand,
  buildReminderPatch,
  buildRestockList,
  copyToClipboard,
  dedupeOrganiseQueues,
  defaultEncryptedBundleFilename,
  formatBytes,
  householdPeople,
  isStillRunning,
  jobLines,
  parseDownloadFilename,
  parseSnoozedEntries,
  toggleMutedKind,
  validateBundlePassphrase,
  webhookState,
} from "./settings";

function makeItem(overrides: Partial<Item> & { id: string; name: string }): Item {
  return {
    brand: "",
    model: "",
    category: "c",
    category_source: "manual",
    category_path: ["General"],
    tags: [],
    aliases: [],
    color: "",
    importance: "normal",
    pinned: null,
    notes: "",
    photo: null,
    purchase: null,
    wardrobe: null,
    garment: false,
    created_at: "2026-01-01T00:00:00Z",
    archived: false,
    last_seen: null,
    location: null,
    version: { commit: null, short: null, blob: null },
    checked_not_at: [],
    last_touched: null,
    home: null,
    owner: null,
    home_place: null,
    owner_place: null,
    away_from_home: false,
    loan: null,
    ...overrides,
  };
}

describe("settings & organise helpers", () => {
  it("formats bytes cleanly", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(1024 * 1024 * 2.5)).toBe("2.50 MB");
  });

  it("handles masked and unmasked webhook configs gracefully", () => {
    expect(webhookState({ webhook_url: "https://ntfy.sh/•••", webhook_configured: true }))
      .toEqual({ configured: true, displayUrl: "https://ntfy.sh/•••" });
    expect(webhookState({ webhook_url: null, webhook_configured: true }))
      .toEqual({ configured: true, displayUrl: null });
    expect(webhookState({ webhook_url: null, webhook_configured: false }))
      .toEqual({ configured: false, displayUrl: null });
    expect(webhookState({ webhook_url: "https://example.com/hook" }))
      .toEqual({ configured: true, displayUrl: "https://example.com/hook" });
    expect(webhookState({ webhook_url: null }))
      .toEqual({ configured: false, displayUrl: null });
  });

  it("omits webhook_url from PATCH unless edited", () => {
    expect(buildReminderPatch({
      enabled: true, interval_minutes: 30, min_priority: 2, webhookDirty: false, webhookDraft: "https://ignored",
    })).toEqual({ enabled: true, interval_minutes: 30, min_priority: 2 });

    expect(buildReminderPatch({
      enabled: true, interval_minutes: 30, min_priority: 2, webhookDirty: true, webhookDraft: "  https://hook.example/a  ",
    })).toEqual({ enabled: true, interval_minutes: 30, min_priority: 2, webhook_url: "https://hook.example/a" });

    expect(buildReminderPatch({
      enabled: false, interval_minutes: 60, min_priority: 3, webhookDirty: true, webhookDraft: "   ",
    })).toEqual({ enabled: false, interval_minutes: 60, min_priority: 3, webhook_url: null });
  });

  it("deduplicates out_of_place and checkup_due items between Reminders and Stale", () => {
    const reminders: ReminderItem[] = [
      { kind: "out_of_place", priority: 5, item_id: "keys", item_name: "Keys", title: "Move Keys", detail: "", action: "put_back" },
      { kind: "checkup_due", priority: 3, item_id: "passport", item_name: "Passport", title: "Check on Passport", detail: "", action: "confirm_location" },
      { kind: "low_stock", priority: 3, item_id: "batteries", item_name: "AA Batteries", title: "AA Batteries low", detail: "", action: "restock", quantity: 1, min_quantity: 4 },
    ];
    const stale = [
      makeItem({ id: "passport", name: "Passport", importance: "critical" }),
      makeItem({ id: "umbrella", name: "Umbrella" }),
    ];
    const { activeReminders, dedupedStale } = dedupeOrganiseQueues(reminders, stale);
    expect(activeReminders.map((r) => r.item_id)).toEqual(["passport", "batteries"]);
    expect(dedupedStale.map((i) => i.id)).toEqual(["umbrella"]);
  });

  it("builds a restock checklist for active low-stock items", () => {
    const items = [
      makeItem({
        id: "aa", name: "AA Batteries",
        inventory: { quantity: 1, min_quantity: 4, unit: "pcs" },
        location: { id: "rack", phrase: "Rack A, Garage", path: ["Garage", "Rack A"], kind: "zone" },
      }),
      makeItem({
        id: "soap", name: "Dish Soap",
        inventory: { quantity: 2, min_quantity: 1, unit: "bottles" },
      }),
      makeItem({
        id: "old", name: "Old Tape", archived: true,
        inventory: { quantity: 0, min_quantity: 2, unit: "rolls" },
      }),
    ];
    expect(buildRestockList(items)).toBe("- AA Batteries (1/4 pcs) — Rack A, Garage");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("includes deduplicated muted_kinds in buildReminderPatch when provided", () => {
    expect(buildReminderPatch({
      enabled: true, interval_minutes: 30, min_priority: 3, webhookDirty: false, webhookDraft: "",
      muted_kinds: ["low_stock", "low_stock", "warranty_expiring"],
    })).toEqual({
      enabled: true, interval_minutes: 30, min_priority: 3,
      muted_kinds: ["low_stock", "warranty_expiring"],
    });

    expect(buildReminderPatch({
      enabled: true, interval_minutes: 30, min_priority: 3, webhookDirty: false, webhookDraft: "",
      muted_kinds: [],
    })).toEqual({
      enabled: true, interval_minutes: 30, min_priority: 3,
      muted_kinds: [],
    });
  });

  it("toggles reminder kinds and drops unknown strings", () => {
    expect(toggleMutedKind([], "low_stock")).toEqual(["low_stock"]);
    expect(toggleMutedKind(["low_stock", "out_of_place"], "low_stock")).toEqual(["out_of_place"]);
    expect(toggleMutedKind(["unknown_kind", "low_stock", "low_stock"], "overdue_loan"))
      .toEqual(["low_stock", "overdue_loan"]);
  });

  it("parses active snoozed entries sorted soonest-first and skips expired/malformed keys", () => {
    const now = Date.parse("2026-10-10T12:00:00Z");
    const entries = parseSnoozedEntries({
      "warranty_expiring:laptop": "2026-10-12T12:00:00Z",
      "low_stock:batteries": "2026-10-10T15:00:00Z",
      "custom_kind:item:with:colon": "2026-10-11T00:00:00Z",
      "overdue_loan:expired": "2026-10-10T12:00:00Z",
      "overdue_loan:past": "2026-10-09T12:00:00Z",
      bad: "2026-10-20T00:00:00Z",
      ":missing-kind": "2026-10-20T00:00:00Z",
      "low_stock:": "2026-10-20T00:00:00Z",
      "checkup_due:bad-date": "not-a-date",
    }, now);
    expect(entries).toEqual([
      {
        key: "low_stock:batteries",
        kind: "low_stock",
        kindLabel: "Low stock",
        item_id: "batteries",
        until: "2026-10-10T15:00:00Z",
      },
      {
        key: "custom_kind:item:with:colon",
        kind: "custom_kind",
        kindLabel: "custom kind",
        item_id: "item:with:colon",
        until: "2026-10-11T00:00:00Z",
      },
      {
        key: "warranty_expiring:laptop",
        kind: "warranty_expiring",
        kindLabel: "Expiring warranties",
        item_id: "laptop",
        until: "2026-10-12T12:00:00Z",
      },
    ]);
  });

  it("validates bundle passphrases without trimming", () => {
    expect(validateBundlePassphrase("", "")).toBe("Enter a passphrase.");
    expect(validateBundlePassphrase("short", "short")).toBe("Use at least 8 characters.");
    expect(validateBundlePassphrase("a".repeat(257), "a".repeat(257))).toBe("Use 256 characters or fewer.");
    expect(validateBundlePassphrase("secret123", "secret124")).toBe("Passphrases do not match.");
    expect(validateBundlePassphrase("  pass1234  ", "pass1234")).toBe("Passphrases do not match.");
    expect(validateBundlePassphrase("  pass1234  ", "  pass1234  ")).toBeNull();
    expect(validateBundlePassphrase("a".repeat(256), "a".repeat(256))).toBeNull();
  });

  it("parses and sanitizes Content-Disposition filenames", () => {
    const fb = "fallback.bundle.enc";
    expect(parseDownloadFilename(null, fb)).toBe(fb);
    expect(parseDownloadFilename('attachment; filename="my-world.bundle.enc"', fb)).toBe("my-world.bundle.enc");
    expect(parseDownloadFilename("attachment; filename=plain.bundle.enc; size=42", fb)).toBe("plain.bundle.enc");
    expect(parseDownloadFilename("attachment; filename*=UTF-8''home%20backup%202026.bundle.enc", fb))
      .toBe("home backup 2026.bundle.enc");
    expect(parseDownloadFilename('attachment; filename="../../evil\\path\u0000name.enc"', fb)).toBe("....evilpathname.enc");
    expect(parseDownloadFilename('attachment; filename=".."', fb)).toBe(fb);
    expect(parseDownloadFilename('attachment; filename="/"', fb)).toBe(fb);
    expect(parseDownloadFilename("attachment; filename*=UTF-8''%E0%A4%A", fb)).toBe(fb);
  });

  it("formats default encrypted bundle filename with local YYYYMMDD", () => {
    expect(defaultEncryptedBundleFilename(new Date(2026, 0, 5, 10, 30, 0))).toBe("lastseen-world-20260105.bundle.enc");
    expect(defaultEncryptedBundleFilename(new Date(2026, 11, 22, 23, 59, 0))).toBe("lastseen-world-20261222.bundle.enc");
  });

  it("extracts unique sorted household people recursively from Place trees", () => {
    const node = (id: string, name: string, kind: Place["kind"], children: Place[] = []): Place => ({
      id, name, kind, parent: null, phrase: name, path: [name],
      search_cost_s: null, effective_search_cost_s: 10, notes: "", item_count: 0, children,
    });
    const tree: Place[] = [
      node("home", "Home", "home", [
        node("living", "Living Room", "room", [
          node("sofa", "Sofa", "zone", [node("cushion", "Cushion", "spot")]),
        ]),
        node("people", "People", "virtual", [
          node("p2", " Sam ", "person"),
          node("p1", "Alex", "person"),
          node("p3", "   ", "person"),
        ]),
        node("p2", "Sam duplicate", "person"),
      ]),
    ];
    expect(householdPeople(undefined)).toEqual([]);
    expect(householdPeople(tree)).toEqual([
      { id: "p1", name: "Alex" },
      { id: "p2", name: "Sam" },
    ]);
  });

  it("guards clipboard writes and preserves this binding", async () => {
    vi.stubGlobal("navigator", {});
    await expect(copyToClipboard("hi", "Nope")).rejects.toThrow("Nope");

    let seenThis: unknown;
    const clipboard = {
      writeText: vi.fn(function (this: unknown, text: string) {
        seenThis = this;
        return Promise.resolve(text);
      }),
    };
    vi.stubGlobal("navigator", { clipboard });
    await copyToClipboard("hello");
    expect(clipboard.writeText).toHaveBeenCalledWith("hello");
    expect(seenThis).toBe(clipboard);
  });

  it("builds origin-aware agent briefing curl command with safe fallback", () => {
    expect(agentBriefingCommand("https://home.tail.ts.net:8443/")).toBe("curl -s https://home.tail.ts.net:8443/api/agent/briefing");
    expect(agentBriefingCommand("http://localhost:5173///")).toBe("curl -s http://localhost:5173/api/agent/briefing");
    expect(agentBriefingCommand(undefined)).toBe("curl -s http://127.0.0.1:8000/api/agent/briefing");
    expect(agentBriefingCommand("")).toBe("curl -s http://127.0.0.1:8000/api/agent/briefing");
    expect(agentBriefingCommand("null")).toBe("curl -s http://127.0.0.1:8000/api/agent/briefing");
  });

  it("says how each slow job is going, or went last", () => {
    const kinds = ["pack", "push", "clean", "archive", "remind"].map((kind) => ({ kind, label: kind.toUpperCase(), last: null as JobList["kinds"][0]["last"] }));
    const job = { id: "j", by: "clock" as const, asked_at: "a", started_at: null, not_before: null, tries: 0, label: "" };
    kinds[1].last = { ok: false, detail: "No route to host.", started_at: null, finished_at: "T2", last_ok_at: "T1", failures: 2 };
    kinds[2].last = { ok: true, detail: "Removed 2 unused photos.", started_at: null, finished_at: "T3", last_ok_at: "T3", failures: 0 };
    kinds[3].last = { ...kinds[1].last, last_ok_at: null };
    const at = (t: string) => `at ${t}`;
    const list: JobList = { worker: true, running: { ...job, kind: "pack" }, waiting: [{ ...job, kind: "push", tries: 1, not_before: "T9" }], kinds };
    expect(jobLines(list, at).map((l) => [l.state, l.detail])).toEqual([
      ["Running", ""],
      ["Failed", "No route to host. Trying again after at T9."],
      ["OK", "Removed 2 unused photos. at T3"],
      ["Failed", "No route to host. at T2."],
      ["Not yet", ""],
    ]);
    expect(jobLines({ ...list, waiting: [{ ...job, kind: "push" }] }, at)[1].state).toBe("Waiting");
    expect(jobLines({ ...list, waiting: [] }, at)[1].detail).toBe("No route to host. at T2. It last worked at T1.");
    expect(isStillRunning({ job })).toBe(true);
    expect(isStillRunning({ head: "x" })).toBe(false);
  });
});
