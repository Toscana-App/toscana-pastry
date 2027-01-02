import { describe, expect, it, vi } from "vitest";
import { TEST_NOW, TEST_TIME_ZONE } from "./test-clock";

describe("test clock", () => {
  it("starts every test at the suite's fixed moment", () => {
    expect(Math.abs(Date.now() - TEST_NOW.getTime())).toBeLessThan(5_000);
  });

  it("starts again at that moment after a test moved the clock", () => {
    vi.setSystemTime(new Date("2030-01-01T00:00:00Z"));
    expect(new Date().getUTCFullYear()).toBe(2030);
  });

  it("does not keep the clock of the previous test", () => {
    expect(new Date().getUTCFullYear()).toBe(TEST_NOW.getUTCFullYear());
  });

  it.skipIf(process.env.TEST_TZ)("runs in Argentina's time zone on every machine", () => {
    expect(TEST_TIME_ZONE).toBe("America/Argentina/Buenos_Aires");
    const hour = new Intl.DateTimeFormat("es-AR", { hour: "2-digit", hourCycle: "h23" });
    expect(hour.format(new Date("2027-01-15T02:30:00Z"))).toBe("23");
    // 02:30 UTC is still the previous day in Argentina (UTC-3).
    expect(new Date("2027-01-15T02:30:00Z").getDate()).toBe(14);
    expect(new Date("2027-01-15T02:30:00Z").getTimezoneOffset()).toBe(180);
  });
});
