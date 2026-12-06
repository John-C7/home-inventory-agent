import { describe, expect, it } from "vitest";
import { addedDone, bulkDone, checkDone, namesLine, packDone, placeWords, runDone, sightingDone } from "./copy";

const SCENARIO = "SC-028-16";

const bag = { kind: "virtual", name: "Bag", phrase: "In your bag" };
const bowl = { kind: "spot", name: "Key bowl", phrase: "Key bowl of the entry table, Hall" };
const kitchen = { kind: "room", name: "Kitchen", phrase: "Kitchen" };
const room1 = { kind: "room", name: "Room 1", phrase: "Room 1" };

describe(`${SCENARIO} messages say what happened, the same way everywhere`, () => {
  it("says places the way the diary does", () => {
    expect(placeWords(bag)).toBe("in your bag");
    expect(placeWords(bag, "to")).toBe("into your bag");
    expect(placeWords(bowl)).toBe("at the key bowl of the entry table, Hall");
    expect(placeWords(kitchen)).toBe("in the kitchen");
    expect(placeWords(room1)).toBe("in Room 1");
    expect(placeWords({ kind: "virtual", phrase: "At the office" }, "to")).toBe("to the office");
    expect(placeWords(null)).toBe("somewhere");
  });

  it("writes the spec's messages", () => {
    expect(sightingDone("House keys", bowl.phrase)).toBe("House keys → Key bowl of the entry table, Hall");
    expect(checkDone("AirPods Pro", bag)).toBe("AirPods Pro isn't in your bag. The guess moves elsewhere.");
    expect(packDone(["Passport", "Power bank"], bag)).toBe("Packed Passport, Power bank into your bag");
    expect(runDone("Gym", 2, 1)).toBe("Gym: 2 moved, 1 already there");
    expect(runDone("Gym", 3, 0)).toBe("Gym: 3 moved");
    expect(runDone("Gym", 0, 3)).toBe("Gym: 3 already there");
    expect(bulkDone(["Wallet", "Keys"], "In your bag")).toBe("Moved Wallet and Keys → In your bag");
  });

  it("lists names in plain words", () => {
    expect(namesLine(["A"])).toBe("A");
    expect(namesLine(["A", "B"])).toBe("A and B");
    expect(namesLine(["A", "B", "C", "D"])).toBe("A, B, C and D");
    expect(namesLine(["A", "B", "C", "D", "E", "F"])).toBe("A, B, C and 3 more");
  });
});

describe("SC-029-12 the message for a new thing", () => {
  it("says where it is, or what it was filed under", () => {
    expect(addedDone("Bike lock", ["Tools"], "Counter, Kitchen")).toBe("Added Bike lock → Counter, Kitchen");
    expect(addedDone("Bike lock", ["Tools", "Hand tools"])).toBe("Added Bike lock to Tools › Hand tools");
    expect(addedDone("Thing", [])).toBe("Added Thing to Other");
  });
});
