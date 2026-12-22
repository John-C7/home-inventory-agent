import { describe, expect, it } from "vitest";
import { commitQuery, readViaFilter, readView, trailerChips, viaChipLabel } from "./gitlog";

const SCENARIO = "SC-049-06";
const base = { event: null, event_title: null, routine: null, returns: null, via: null, by: null, undoes: null,
  at: "2026-10-03T10:00:00+05:30", happened_at: "2026-10-03T10:00:00+05:30" };

describe(`History as a git log (${SCENARIO})`, () => {
  it("opens as git unless you chose the diary", () => {
    expect(readView(null)).toBe("git");
    expect(readView("git")).toBe("git");
    expect(readView("diary")).toBe("diary");
    expect(readView("nonsense")).toBe("git");
  });

  it("coerces via filter query params to valid options", () => {
    expect(readViaFilter("any")).toBe("any");
    expect(readViaFilter("journal")).toBe("journal");
    expect(readViaFilter("mcp")).toBe("mcp");
    expect(readViaFilter("agent")).toBe("agent");
    expect(readViaFilter(null)).toBe("");
    expect(readViaFilter("")).toBe("");
    expect(readViaFilter("bogus")).toBe("");
  });

  it("labels Via trailers by source", () => {
    expect(viaChipLabel("mcp")).toBe("from MCP");
    expect(viaChipLabel("mcp session-1")).toBe("from MCP");
    expect(viaChipLabel("agent")).toBe("from AI agent");
    expect(viaChipLabel("agent bot")).toBe("from AI agent");
    expect(viaChipLabel("journal")).toBe("from journal");
    expect(viaChipLabel("journal 0123456789ab")).toBe("from journal");
    expect(viaChipLabel("custom-tool")).toBe("custom-tool");
  });

  it("turns trailers into chips: routine, way back, assistant sources, actor, undo, and a different time", () => {
    expect(trailerChips(base)).toEqual([]);
    expect(trailerChips({ ...base, event: "e_1", routine: "gym" }, (id) => (id === "gym" ? "Gym" : undefined)).map((c) => c.label))
      .toEqual(["routine Gym"]);
    expect(trailerChips({ ...base, event: "e_1" }).map((c) => c.label)).toEqual(["outing"]);
    expect(trailerChips({ ...base, event: "e_2", returns: "e_1" }).map((c) => c.label)).toEqual(["↩ way back"]);

    const j = trailerChips({ ...base, via: "journal 0123456789ab", happened_at: "2026-10-03T08:10:00+05:30" });
    expect(j.map((c) => c.label)).toEqual(["from journal", "happened 08:10"]);

    const mcp = trailerChips({ ...base, via: "mcp session-42" });
    expect(mcp).toEqual([{ key: "via", label: "from MCP", title: "Via: mcp session-42" }]);

    const agent = trailerChips({ ...base, via: "agent planner" });
    expect(agent).toEqual([{ key: "via", label: "from AI agent", title: "Via: agent planner" }]);

    const byAlex = trailerChips({ ...base, by: "Alex" });
    expect(byAlex).toEqual([{ key: "by", label: "By: Alex", title: "By: Alex", href: "#/history?by=Alex" }]);

    const bySpace = trailerChips({ ...base, by: "Sam Lee" });
    expect(bySpace[0]).toMatchObject({ label: "By: Sam Lee", href: "#/history?by=Sam%20Lee" });

    const u = trailerChips({ ...base, undoes: "abcdef1234567" });
    expect(u[0]).toMatchObject({ label: "undoes abcdef1", href: "#/history?commit=abcdef1234567" });
  });

  it("builds the commits query with only the filters in use", () => {
    const none = { kinds: [], item: "", q: "", day: "", place: "", weekday: "", via: "" as const, by: "" };
    expect(commitQuery(none)).toBe("limit=60");
    expect(commitQuery({ ...none, via: "any" })).toBe("limit=60&via=any");
    expect(commitQuery({ ...none, via: "mcp", by: "  Alex  " })).toBe("limit=60&via=mcp&by=Alex");
    expect(commitQuery({ ...none, via: "agent", by: "   " })).toBe("limit=60&via=agent");
    expect(commitQuery({ ...none, kinds: ["event", "move"], weekday: "Mon", via: "journal" }))
      .toBe("limit=60&kind=event%2Cmove&weekday=Mon&via=journal");
  });
});
