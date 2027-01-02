import { describe, expect, it } from "vitest";
import { isValidCuit } from "./cuit";

// Made-up CUITs: the check digit is computed, they are nobody's.
describe("isValidCuit", () => {
  it.each(["20123456786", "30000000007", "27000000006"])("accepts %s", (cuit) => {
    expect(isValidCuit(cuit)).toBe(true);
  });

  it.each([
    ["a wrong check digit", "20123456785"],
    ["10 digits", "2012345678"],
    ["12 digits", "201234567860"],
    ["letters", "20A23456786"],
    ["full-width digits", "２０１２３４５６７８６"],
  ])("rejects %s", (_label, cuit) => {
    expect(isValidCuit(cuit)).toBe(false);
  });
});
