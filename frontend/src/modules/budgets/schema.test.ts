import { describe, expect, it } from "vitest";
import { budgetClientSchema, budgetItemsSchema, budgetItemsSchemaFor } from "./schema";


describe("budgetClientSchema", () => {
  it("acepta nombre + teléfono válidos", () => {
    const res = budgetClientSchema.safeParse({ name: "María", phone: "11-2233-4455" });
    expect(res.success).toBe(true);
  });

  it("rejeca nombre vacío/corto y teléfono corto", () => {
    expect(budgetClientSchema.safeParse({ name: "M", phone: "11-2233-4455" }).success).toBe(false);
    expect(budgetClientSchema.safeParse({ name: "María", phone: "11" }).success).toBe(false);
    expect(budgetClientSchema.safeParse({ name: "", phone: "" }).success).toBe(false);
  });

  it("rechaza teléfono con letras", () => {
    const res = budgetClientSchema.safeParse({ name: "María", phone: "11-22a3-4455" });
    expect(res.success).toBe(false);
  });
});

describe("budgetItemsSchema", () => {
  const base = {
    mode: "cost_plus" as const,
    margin_pct: "",
    items: [{ product_id: "p1", qty: 1, price_override: "" }],
  };

  it("acepta cost_plus con margen vacío (margen del tenant)", () => {
    expect(budgetItemsSchema.safeParse(base).success).toBe(true);
  });

  it("acepta manual con overrides en centavos y precio de motor ('')", () => {
    const res = budgetItemsSchema.safeParse({
      mode: "manual",
      margin_pct: "",
      items: [
        { product_id: "p1", qty: 2, price_override: 120000 },
        { product_id: "p2", qty: 1, price_override: "" },
      ],
    });
    expect(res.success).toBe(true);
  });

  it("exige al menos un ítem y un producto elegido", () => {
    expect(budgetItemsSchema.safeParse({ ...base, items: [] }).success).toBe(false);
    expect(
      budgetItemsSchema.safeParse({ ...base, items: [{ product_id: "", qty: 1, price_override: "" }] })
        .success,
    ).toBe(false);
  });

  it("valida cantidad: entero, mínimo 1, máximo 99", () => {
    const withQty = (qty: number) =>
      budgetItemsSchema.safeParse({ ...base, items: [{ product_id: "p1", qty, price_override: "" }] });
    expect(withQty(0).success).toBe(false);
    expect(withQty(100).success).toBe(false);
    expect(withQty(2.5).success).toBe(false);
    expect(withQty(2).success).toBe(true);
  });

  it("valida margen: 0–200, vacío permitido", () => {
    const withMargin = (margin_pct: string | number) =>
      budgetItemsSchema.safeParse({ ...base, margin_pct });
    expect(withMargin(-1).success).toBe(false);
    expect(withMargin(201).success).toBe(false);
    expect(withMargin(200).success).toBe(true);
    expect(withMargin(0).success).toBe(true);
  });

  it("rechaza modo desconocido", () => {
    expect(budgetItemsSchema.safeParse({ ...base, mode: "auto" as never }).success).toBe(false);
  });
});

describe("budgetItemsSchemaFor (sabor por ítem, US-SAB-07)", () => {
  const base = {
    mode: "cost_plus" as const,
    margin_pct: "" as const,
    items: [{ product_id: "p1", qty: 1, price_override: "" as const }],
  };
  const withFlavors = budgetItemsSchemaFor(new Set(["p1"]));

  it("exige sabor cuando el producto tiene sabores", () => {
    const res = withFlavors.safeParse(base);
    expect(res.success).toBe(false);
    expect(res.error?.issues[0]?.path).toEqual(["items", 0, "variant_id"]);
    expect(res.error?.issues[0]?.message).toBe("Elegí un sabor");
  });

  it("acepta dos ítems del mismo producto con sabores distintos", () => {
    const res = withFlavors.safeParse({
      ...base,
      items: [
        { product_id: "p1", variant_id: "v1", qty: 2, price_override: "" },
        { product_id: "p1", variant_id: "v2", qty: 1, price_override: "" },
      ],
    });
    expect(res.success).toBe(true);
  });

  it("un producto sin sabores sigue igual que hoy", () => {
    const res = withFlavors.safeParse({
      ...base,
      items: [{ product_id: "p2", qty: 1, price_override: "" }],
    });
    expect(res.success).toBe(true);
  });
});
