import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "@/lib/api";
import {
  fetchAllergenNotice,
  fetchStorefront,
  pickupSentence,
  toAllergenNotice,
  toStorefrontInfo,
} from "./service";
import { DEFAULT_ALLERGEN_NOTICE } from "@/modules/allergens/allergens";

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

describe("allergen notice", () => {
  beforeEach(() => {
    vi.mocked(apiFetch).mockReset();
  });

  it("uses the admin's text", () => {
    expect(toAllergenNotice({ allergen_notice: "Puede contener trazas de maní." })).toBe(
      "Puede contener trazas de maní.",
    );
  });

  it("falls back to the default text when missing or blank", () => {
    expect(toAllergenNotice({ allergen_notice: "  " })).toBe(DEFAULT_ALLERGEN_NOTICE);
    expect(toAllergenNotice(null)).toBe(DEFAULT_ALLERGEN_NOTICE);
  });

  it("shows the default text when the request fails", async () => {
    vi.mocked(apiFetch).mockImplementation(async () => {
      throw new Error("offline");
    });
    await expect(fetchAllergenNotice()).resolves.toBe(DEFAULT_ALLERGEN_NOTICE);
  });
});
