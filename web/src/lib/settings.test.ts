import { describe, expect, it } from "vitest";
import type { Item, ReminderItem } from "../types";
import { buildReminderPatch, buildRestockList, dedupeOrganiseQueues, formatBytes, webhookState } from "./settings";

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
});
