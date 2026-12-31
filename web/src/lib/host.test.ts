import { describe, expect, it } from "vitest";
import { hosted, inviteFrom } from "./host";

describe("SC-065-09 the screens of a hosted home", () => {
  it("reads the invitation from the link, and nothing else", () => {
    expect(inviteFrom("#/join/Ab_-0123456789abcdefghij")).toBe("Ab_-0123456789abcdefghij");
    for (const h of ["", "#/", "#/join/", "#/join/short", "#/pair/K7QM-4TXP", "#/join/a b c d e f g h", "#/join/abcdefghijkl/x"]) expect(inviteFrom(h)).toBe("");
  });
  it("is off unless the server said so in the page", () => { expect(hosted).toBe(false); });
});
