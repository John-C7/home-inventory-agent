import { describe, expect, it } from "vitest";
import { answerPlan, answerSentence, checkedWords, dayWords, seenLine, touchedAt } from "./answer";

const SCENARIO = "SC-030-11";

const NOW = new Date(2026, 9, 2, 12, 0).getTime();
const minsAgo = (m: number) => new Date(NOW - m * 60000).toISOString();
const hoursAgo = (h: number) => minsAgo(h * 60);

const likely = [
  { location: "hall-coat-hooks", phrase: "Coat hooks, Hall", p: 0.46 },
  { location: "elsewhere", phrase: "Somewhere else", p: 0.3 },
  { location: "car", phrase: "In the car", p: 0.14 },
  { location: "bag", phrase: "In your bag", p: 0.1 },
];
const order = ["hall-coat-hooks", "car", "bag"];
const base = { likely, search_order: order, last_seen: { location: "hall-coat-hooks", at: hoursAgo(240) } };

describe(`${SCENARIO} the answer card's words`, () => {
  it("leads with the last place while nothing was ruled out", () => {
    const plan = answerPlan({ ...base, checked_not_at: [] }, NOW);
    expect(plan.heading?.location).toBe("hall-coat-hooks");
    expect(plan.checkFirst).toBe("hall-coat-hooks");
    expect(plan.lastRuledOut).toBeNull();
    expect(plan.nextToTry.map((l) => l.location)).toEqual(["car", "bag", "elsewhere"]);
    expect(plan.allRuledOut).toBe(false);
  });

  it("moves on after 'not at Coat hooks': not Somewhere else, no check first on the ruled-out place", () => {
    const check = { location: "hall-coat-hooks", phrase: "Coat hooks, Hall", at: minsAgo(0) };
    const plan = answerPlan({ ...base, checked_not_at: [check] }, NOW);
    expect(plan.heading?.location).toBe("car");
    expect(plan.lastRuledOut).toEqual(check);
    expect(plan.checkFirst).toBe("car");
    expect(plan.nextToTry.map((l) => l.location)).toEqual(["bag", "elsewhere"]);
    expect(checkedWords(check.at, NOW)).toBe("you checked just now");
  });

  it("forgets a check after a day", () => {
    const plan = answerPlan({ ...base, checked_not_at: [{ location: "hall-coat-hooks", phrase: "Coat hooks, Hall", at: hoursAgo(25) }] }, NOW);
    expect(plan.heading?.location).toBe("hall-coat-hooks");
    expect(plan.lastRuledOut).toBeNull();
  });

  it("says everything is ruled out only when every real place was checked", () => {
    const all = ["hall-coat-hooks", "car", "bag"].map((location, i) => ({ location, phrase: location, at: minsAgo(i * 5) }));
    const plan = answerPlan({ ...base, checked_not_at: all }, NOW);
    expect(plan.allRuledOut).toBe(true);
    expect(plan.heading).toBeNull();
    expect(plan.checkFirst).toBeNull();
    expect(plan.nextToTry.map((l) => l.location)).toEqual(["elsewhere"]);
    expect(answerPlan({ ...base, checked_not_at: all.slice(0, 2) }, NOW).allRuledOut).toBe(false);
    expect(answerPlan({ likely: [], search_order: [], last_seen: null, checked_not_at: [] }, NOW).allRuledOut).toBe(false);
  });

  it("puts the sighting and a newer use on one line", () => {
    const worn = { at: new Date(2026, 9, 1, 8, 10).toISOString(), kind: "worn" as const, ago: "28 h ago" };
    expect(seenLine(new Date(NOW - 21 * 86400000).toISOString(), worn, NOW)).toBe("Last seen 21 d ago · worn yesterday");
    expect(seenLine(hoursAgo(3), null, NOW)).toBe("Last seen 3 h ago");
    expect(seenLine(null, { ...worn, kind: "used", at: hoursAgo(1) }, NOW)).toBe("Not seen yet · used today");
    expect(dayWords(new Date(2026, 8, 28, 9).toISOString(), NOW)).toBe("4 d ago");
  });

  it("sorts by the newer of seen and used", () => {
    expect(touchedAt({ last_seen: { at: hoursAgo(48) }, last_touched: { at: hoursAgo(2), kind: "used", ago: "" } })).toBe(NOW - 2 * 3600000);
    expect(touchedAt({ last_seen: { at: hoursAgo(5) }, last_touched: null })).toBe(NOW - 5 * 3600000);
    expect(touchedAt({ last_seen: null, last_touched: null })).toBeNull();
  });

  it("describes the card in the same words, not the commit", () => {
    const where = { location: { id: "hall-coat-hooks", phrase: "Coat hooks, Hall" }, last_seen: { at: hoursAgo(240) }, last_touched: null };
    const plain = answerPlan({ ...base, checked_not_at: [] }, NOW);
    expect(answerSentence(where, plain, NOW)).toBe("Location: Coat hooks, Hall. Last seen 10 d ago.");
    const check = { location: "hall-coat-hooks", phrase: "Coat hooks, Hall", at: minsAgo(0) };
    const moved = answerPlan({ ...base, checked_not_at: [check] }, NOW);
    expect(answerSentence(where, moved, NOW))
      .toBe("Most likely: In the car. Not at Coat hooks, Hall (you checked just now). Last seen 10 d ago at Coat hooks, Hall.");
    const all = ["hall-coat-hooks", "car", "bag"].map((location) => ({ location, phrase: location, at: minsAgo(1) }));
    expect(answerSentence(where, answerPlan({ ...base, checked_not_at: all }, NOW), NOW)).toMatch(/^Not where it usually is/);
    expect(answerSentence({ location: null, last_seen: null }, plain, NOW)).toBe("Not seen yet.");
  });
});
