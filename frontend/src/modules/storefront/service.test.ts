import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "@/lib/api";
import { fetchStorefront, pickupSentence, toStorefrontInfo } from "./service";

vi.mock("@/lib/api", () => ({ apiFetch: vi.fn() }));

const INFO = { pickup_address: "Calle de ejemplo 123", pickup_hours: "de lunes a viernes de 9 a 18" };

describe("toStorefrontInfo", () => {
  it("keeps both texts", () => {
    expect(toStorefrontInfo(INFO)).toEqual(INFO);
  });

  it.each([
    ["null", null],
    ["a missing field", { pickup_address: "Calle 1" }],
    ["a blank field", { ...INFO, pickup_hours: "  " }],
  ])("returns null for %s", (_label, raw) => {
    expect(toStorefrontInfo(raw)).toBeNull();
  });
});

describe("pickupSentence", () => {
  it("names the address and the hours", () => {
    expect(pickupSentence(INFO)).toBe(
      "Retirá tu pedido en Calle de ejemplo 123, de lunes a viernes de 9 a 18.",
    );
  });

  it("does not end in two periods when the hours end in one", () => {
    expect(pickupSentence({ ...INFO, pickup_hours: "de 9 a 18 h." })).toBe(
      "Retirá tu pedido en Calle de ejemplo 123, de 9 a 18 h.",
    );
  });

  it("falls back to WhatsApp without data", () => {
    expect(pickupSentence(null)).toBe("Te pasamos la dirección por WhatsApp.");
  });
});

describe("fetchStorefront", () => {
  beforeEach(() => {
    vi.mocked(apiFetch).mockReset();
  });

  it("calls GET /storefront", async () => {
    vi.mocked(apiFetch).mockResolvedValue(INFO);
    await expect(fetchStorefront()).resolves.toEqual(INFO);
    expect(apiFetch).toHaveBeenCalledWith("/storefront");
  });
});
