import { describe, expect, it } from "vitest";
import { isValidCbu } from "./cbu";

// Made-up numbers built with the check-digit algorithm; not real accounts.
const VALID = "0000003110000000000120";

describe("isValidCbu", () => {
  it("accepts 22 digits with both check digits right", () => {
    expect(isValidCbu(VALID)).toBe(true);
  });

  it.each([
    ["21 digits", VALID.slice(0, 21)],
    ["23 digits", `${VALID}0`],
    ["letters", `${VALID.slice(0, 21)}a`],
    ["spaces", "0000 0031 1000 0000 0001 20"],
    ["wrong bank-block check digit", `${VALID.slice(0, 7)}9${VALID.slice(8)}`],
    ["wrong account-block check digit", `${VALID.slice(0, 21)}9`],
    ["empty", ""],
  ])("rejects %s", (_label, value) => {
    expect(isValidCbu(value)).toBe(false);
  });
});
