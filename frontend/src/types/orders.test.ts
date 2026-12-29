import { describe, expect, it } from "vitest";
import { cartLineName, orderItemName } from "./orders";

describe("nombres de línea con sabor (US-SAB-04)", () => {
  it("cartLineName une producto y sabor, o deja el producto solo", () => {
    expect(cartLineName({ name: "Budín", variant_name: "Chocolate" })).toBe("Budín · Chocolate");
    expect(cartLineName({ name: "Torta", variant_name: null })).toBe("Torta");
    expect(cartLineName({ name: "Torta" })).toBe("Torta");
  });

  it("orderItemName usa display_name y cae al nombre del producto en pedidos viejos", () => {
    expect(orderItemName({ product_name: "Budín", display_name: "Budín · Chocolate" })).toBe(
      "Budín · Chocolate",
    );
    expect(orderItemName({ product_name: "Torta" })).toBe("Torta");
  });
});
