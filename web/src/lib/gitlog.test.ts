import { describe, expect, it } from "vitest";
import { commitQuery, readView, trailerChips } from "./gitlog";

const SCENARIO = "SC-049-06";
const base = { event: null, event_title: null, routine: null, returns: null, via: null, undoes: null,
  at: "2026-10-03T10:00:00+05:30", happened_at: "2026-10-03T10:00:00+05:30" };

describe(`History as a git log (${SCENARIO})`, () => {
  it("opens as git unless you chose the diary", () => {
    expect(readView(null)).toBe("git");
    expect(readView("git")).toBe("git");
    expect(readView("diary")).toBe("diary");
    expect(readView("nonsense")).toBe("git");
  });

  it("turns trailers into chips: routine, way back, assistant, undo, and a different time", () => {
    expect(trailerChips(base)).toEqual([]);
    expect(trailerChips({ ...base, event: "e_1", routine: "gym" }, (id) => (id === "gym" ? "Gym" : undefined)).map((c) => c.label))
      .toEqual(["routine Gym"]);
    expect(trailerChips({ ...base, event: "e_1" }).map((c) => c.label)).toEqual(["outing"]);
    expect(trailerChips({ ...base, event: "e_2", returns: "e_1" }).map((c) => c.label)).toEqual(["↩ way back"]);
    const j = trailerChips({ ...base, via: "journal 0123456789ab", happened_at: "2026-10-03T08:10:00+05:30" });
    expect(j.map((c) => c.label)).toEqual(["from your assistant", "happened 08:10"]);
    const u = trailerChips({ ...base, undoes: "abcdef1234567" });
    expect(u[0]).toMatchObject({ label: "undoes abcdef1", href: "#/history?commit=abcdef1234567" });
  });

  it("builds the commits query with only the filters in use", () => {
    const none = { kinds: [], item: "", q: "", day: "", place: "", weekday: "", via: false };
    expect(commitQuery(none)).toBe("limit=60");
    expect(commitQuery({ ...none, kinds: ["event", "move"], weekday: "Mon", via: true }))
      .toBe("limit=60&kind=event%2Cmove&weekday=Mon&via=journal");
  });
});
