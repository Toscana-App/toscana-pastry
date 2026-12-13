import { describe, expect, it } from "vitest";
import { orderCreateSchema, orderCreateSchemaFor } from "./schema";
import type { OrderCreatePayload } from "./types";

const base: OrderCreatePayload = {
  customer_id: "c1",
  date: "2026-10-01",
  margin_pct: null,
  items: [{ product_id: "p1", qty: 2, portions: null, note: "" }],
};

describe("orderCreateSchema (payload real del wizard)", () => {
  it("acepta porciones vacías (null) y margen del negocio (null)", () => {
    expect(orderCreateSchema.safeParse(base).success).toBe(true);
  });

  it("acepta un margen override como string numérico", () => {
    const res = orderCreateSchema.safeParse({ ...base, margin_pct: "20" });
    expect(res.success).toBe(true);
    expect(orderCreateSchema.safeParse({ ...base, margin_pct: "12.5" }).success).toBe(true);
  });

  it("rechaza margen > 200 o no numérico", () => {
    expect(orderCreateSchema.safeParse({ ...base, margin_pct: "201" }).success).toBe(false);
    expect(orderCreateSchema.safeParse({ ...base, margin_pct: "abc" }).success).toBe(false);
  });

  it("acepta porciones numéricas y rechaza fuera de rango", () => {
    const withPortions = (portions: number) => ({
      ...base,
      items: [{ product_id: "p1", qty: 1, portions, note: "" }],
    });
    expect(orderCreateSchema.safeParse(withPortions(12)).success).toBe(true);
    expect(orderCreateSchema.safeParse(withPortions(0)).success).toBe(false);
    expect(orderCreateSchema.safeParse(withPortions(1000)).success).toBe(false);
  });

  it("rechaza pedido sin ítems", () => {
    expect(orderCreateSchema.safeParse({ ...base, items: [] }).success).toBe(false);
  });
});

describe("orderCreateSchemaFor (sabor por ítem, US-SAB-05)", () => {
  const withFlavors = orderCreateSchemaFor(new Set(["p1"]));

  it("acepta variant_id en el ítem", () => {
    const res = orderCreateSchema.safeParse({
      ...base,
      items: [{ product_id: "p1", variant_id: "v1", qty: 2, portions: null, note: "" }],
    });
    expect(res.success).toBe(true);
  });

  it("exige sabor cuando el producto tiene sabores", () => {
    const res = withFlavors.safeParse(base);
    expect(res.success).toBe(false);
    expect(res.error?.issues[0]?.message).toBe("Elegí un sabor en la línea 1");
    expect(res.error?.issues[0]?.path).toEqual(["items", 0, "variant_id"]);
  });

  it("acepta el producto con sabores cuando la línea lo trae", () => {
    const res = withFlavors.safeParse({
      ...base,
      items: [{ product_id: "p1", variant_id: "v1", qty: 2, portions: null, note: "" }],
    });
    expect(res.success).toBe(true);
  });

  it("un producto sin sabores sigue igual que hoy", () => {
    const res = withFlavors.safeParse({
      ...base,
      items: [{ product_id: "p2", qty: 1, portions: null, note: "" }],
    });
    expect(res.success).toBe(true);
  });
});
