import { describe, expect, it } from "vitest";
import { formatCbu, formatCuit } from "./format";

describe("formatCbu", () => {
  it("groups 22 digits in blocks of 4", () => {
    expect(formatCbu("0000003110000000000120")).toBe("0000 0031 1000 0000 0001 20");
  });

  it("does not double the spaces of an already grouped value", () => {
    expect(formatCbu("0000 0031 1000 0000 0001 20")).toBe("0000 0031 1000 0000 0001 20");
  });
});

describe("formatCuit", () => {
  it("adds the dashes to 11 digits", () => {
    expect(formatCuit("20123456786")).toBe("20-12345678-6");
  });

  it("leaves a value that is not 11 digits as is", () => {
    expect(formatCuit("123")).toBe("123");
  });
});
