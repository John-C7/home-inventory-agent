import { describe, expect, it } from "vitest";
import { buildPaletteRows, type PaletteHit, type PaletteTarget } from "./palette";

const SCENARIO = "SC-027-03";

const hit = (id: string, name: string): PaletteHit => ({
  item: { id, name, category_path: ["Sport"] },
  location: { id: "hall-cupboard", phrase: "Cupboard, Hall" },
  last_seen: { at: "2026-09-30T10:00:00Z" },
});

const targets: PaletteTarget[] = [
  { id: "find", label: "Find", hash: "#/" },
  { id: "events", label: "Events", hash: "#/events", keywords: "trip snorkel kit" },
  { id: "lists", label: "Lists", hash: "#/lists", keywords: "packing kit" },
];

describe(`${SCENARIO} command palette row order`, () => {
  it("quick log, hits, add, then the pages that match", () => {
    const rows = buildPaletteRows({
      query: "snorkel kit",
      quick: { text: "snorkel kit", intent: "used", summary: "Log a use today: Snorkel", ready: true },
      hits: [hit("snorkel", "Snorkel"), hit("dive-kit", "Dive kit")],
      targets,
    });
    expect(rows.map((r) => r.kind)).toEqual(["quick", "item", "item", "lost", "add", "nav"]);
    expect(rows[0].label).toBe("Log a use today: Snorkel");
    expect(rows[1].label).toBe("Snorkel");
    expect(rows[2].label).toBe("Dive kit");
    expect(rows[3].label).toBe("Help me find Snorkel");       // spec 033: lost mode for the best match
    expect(rows[4].label).toBe("Add “snorkel kit” as a new item");
    expect(rows[5].id).toBe("nav:events");
  });

  it("leaves out a quick log that isn't ready, or is for older text", () => {
    const notReady = buildPaletteRows({
      query: "snorkel kit", quick: { text: "snorkel kit", intent: "seen", summary: "", ready: false }, hits: [], targets,
    });
    expect(notReady.map((r) => r.kind)).toEqual(["add", "nav"]);
    const stale = buildPaletteRows({
      query: "snorkel kit", quick: { text: "snorkel", intent: "used", summary: "Log a use today: Snorkel", ready: true }, hits: [], targets,
    });
    expect(stale[0].kind).toBe("add");
  });

  it("a seen preview reads Log: …; an exact name match drops the add row; no query lists every page", () => {
    const rows = buildPaletteRows({
      query: "keys bowl", quick: { text: "keys bowl", intent: "seen", summary: "House keys → Key bowl, Hall", ready: true },
      hits: [hit("keys", "Keys bowl")], targets,
    });
    expect(rows[0].label).toBe("Log: House keys → Key bowl, Hall");
    expect(rows.some((r) => r.kind === "add")).toBe(false);
    expect(buildPaletteRows({ query: "", targets }).map((r) => r.id)).toEqual(["nav:find", "nav:events", "nav:lists"]);
  });
});

describe("SC-033-14 the palette opens lost mode", () => {
  it("“lost my snorkel” is the first row and opens the search; the best match offers it too", () => {
    const rows = buildPaletteRows({
      query: "lost my snorkel",
      quick: { text: "lost my snorkel", intent: "search", summary: "Help me find Snorkel", ready: true, navigate: "#/lost/snorkel" },
      hits: [hit("snorkel", "Snorkel")], targets,
    });
    expect(rows[0]).toEqual({ kind: "lost", id: "lost:quick", label: "Help me find Snorkel", hash: "#/lost/snorkel" });
    expect(rows.filter((r) => r.kind === "lost")).toHaveLength(1);         // not twice for the same thing
    const never = buildPaletteRows({ query: "snorkel", hits: [{ ...hit("snorkel", "Snorkel"), location: null, last_seen: null }], targets });
    expect(never.some((r) => r.kind === "lost")).toBe(false);              // never seen: nowhere to start
  });
});
