import { describe, expect, it } from "vitest";
import {
  dueWords, forDays, inDays, loanLine, loanRow, NEW_PERSON, personOptions, personValue, putBackDone, reminderText, sinceWords, theThing,
} from "./loans";

const SCENARIO = "SC-034-16";
// Saturday 3 Oct 2026, mid-morning
const now = new Date(2026, 9, 3, 10, 30);

describe(`${SCENARIO} due dates and loans in words`, () => {
  it("says when it's due", () => {
    expect(dueWords("2026-10-03", now)).toBe("due today");
    expect(dueWords("2026-10-04", now)).toBe("due tomorrow");
    expect(dueWords("2026-10-09", now)).toBe("due Fri");
    expect(dueWords("2026-10-10", now)).toBe("due 10 Oct");
    expect(dueWords("2027-01-09", now)).toBe("due 9 Jan 2027");
    expect(dueWords("2026-10-02", now)).toBe("1 day overdue");
    expect(dueWords("2026-09-30", now)).toBe("3 days overdue");
    expect(dueWords(null, now)).toBeNull();
  });

  it("says since when and for how long", () => {
    expect(sinceWords("2026-10-03T08:00:00+02:00", now)).toBe("today");
    expect(sinceWords(new Date(2026, 9, 2, 22).toISOString(), now)).toBe("yesterday");
    expect(sinceWords(new Date(2026, 8, 8, 12).toISOString(), now)).toBe("8 Sep");
    expect(forDays(0)).toBe("since today");
    expect(forDays(1)).toBe("for 1 day");
    expect(forDays(23)).toBe("for 23 days");
  });

  it("writes the card's line and Today's rows", () => {
    const lent = { direction: "out" as const, person_name: "Sam", at: new Date(2026, 8, 8, 12).toISOString(), due: "2026-10-09" };
    expect(loanLine(lent, now)).toBe("With Sam since 8 Sep (lent) · due Fri");
    expect(loanRow("Drill", lent, now)).toBe("Drill — with Sam for 25 days (due Fri)");
    const late = { ...lent, at: new Date(2026, 8, 10, 9).toISOString(), due: "2026-09-30" };
    expect(loanRow("Drill", late, now)).toBe("Drill — with Sam for 23 days (3 days overdue)");
    const borrowed = { direction: "in" as const, person_name: "Priya", at: new Date(2026, 8, 3, 9).toISOString(), due: null };
    expect(loanLine(borrowed, now)).toBe("Priya's · borrowed 3 Sep");
    expect(loanRow("Tent", borrowed, now)).toBe("Tent — Priya's, borrowed 3 Sep");
    expect(loanLine({ ...lent, at: now.toISOString(), due: null }, now)).toBe("With Sam since today (lent)");
  });

  it("writes the reminder and the messages", () => {
    expect(reminderText("Sam", "Drill")).toBe("Hi Sam, could I have the drill back?");
    expect(reminderText("Mum", "AirPods Pro")).toBe("Hi Mum, could I have the AirPods Pro back?");
    expect(theThing("Sony WH-1000XM5 headphones")).toBe("the Sony WH-1000XM5 headphones");
    expect(putBackDone([{ name: "Scissors", phrase: "Drawer 1 of the counter, Kitchen" }])).toBe("Put Scissors back → Drawer 1 of the counter, Kitchen");
    expect(putBackDone([{ name: "A", phrase: "x" }, { name: "B", phrase: "y" }])).toBe("Put 2 things back where they live");
  });

  it("offers known people, then a new one", () => {
    const people = [{ id: "sam", name: "Sam", open_loans: 2 }, { id: "mum", name: "Mum" }];
    const opts = personOptions(people, "Priya");
    expect(opts.map((o) => o.label)).toEqual(["Sam", "Mum", "New person: Priya"]);
    expect(opts[0].hint).toBe("has 2 things");
    expect(personOptions(people, "sam").some((o) => o.id.startsWith(NEW_PERSON))).toBe(false);
    expect(personValue(`${NEW_PERSON}Priya`)).toBe("Priya");
    expect(personValue("sam")).toBe("sam");
    expect(inDays(7, now)).toBe("2026-10-10");
    expect(inDays(30, now)).toBe("2026-11-02");
  });
});
