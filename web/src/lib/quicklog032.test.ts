import { describe, expect, it } from "vitest";
import { addTaken } from "./quicklog";

const SCENARIO = "SC-032-05";

describe(`${SCENARIO} adding what you forgot to a typed trip`, () => {
  it("adds “with …” or “and …”", () => {
    expect(addTaken("going to the gym", "Gym card")).toBe("going to the gym with gym card");
    expect(addTaken("going to the gym with water bottle.", "Gym card")).toBe("going to the gym with water bottle and gym card");
    expect(addTaken("off to tennis carrying balls", "Water bottle")).toBe("off to tennis carrying balls and water bottle");
  });
});
