import { describe, expect, it } from "vitest";
import { productFormSchema } from "./schema";

const VALID = {
  name: "Torta de chocolate",
  category: "Tortas",
  description: "",
  prep_time_min: 60,
  servings: 8,
  difficulty: "simple" as const,
  tags: [],
  recipe: [{ ingredient_id: "harina", qty: 250, unit: "g" as const }],
};

describe("productFormSchema", () => {
  it("acepta un producto válido con receta", () => {
    expect(productFormSchema.safeParse(VALID).success).toBe(true);
  });

  it("exige al menos un insumo en la receta (RF-P4-06)", () => {
    const result = productFormSchema.safeParse({ ...VALID, recipe: [] });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].message).toBe(
        "La receta necesita al menos un insumo",
      );
    }
  });

  it("rechaza cantidades <= 0 en la receta", () => {
    const result = productFormSchema.safeParse({
      ...VALID,
      recipe: [{ ingredient_id: "harina", qty: 0, unit: "g" }],
    });
    expect(result.success).toBe(false);
  });

  it("rechaza unidades fuera del contrato", () => {
    const result = productFormSchema.safeParse({
      ...VALID,
      recipe: [{ ingredient_id: "harina", qty: 1, unit: "lb" }],
    });
    expect(result.success).toBe(false);
  });

  it("exige nombre de al menos 2 caracteres y categoría", () => {
    expect(productFormSchema.safeParse({ ...VALID, name: "T" }).success).toBe(
      false,
    );
    expect(
      productFormSchema.safeParse({ ...VALID, category: " " }).success,
    ).toBe(false);
  });

  it("exige tiempo de preparación > 0 (RF-P4-06)", () => {
    expect(
      productFormSchema.safeParse({ ...VALID, prep_time_min: 0 }).success,
    ).toBe(false);
  });

  it("rechaza campos desconocidos (extra=forbid del backend)", () => {
    const result = productFormSchema.safeParse({ ...VALID, price: 1500 });
    expect(result.success).toBe(false);
  });

  it("available es opcional (nace oculto hasta publicarlo)", () => {
    const parsed = productFormSchema.safeParse(VALID);
    expect(parsed.success).toBe(true);
    if (parsed.success) expect(parsed.data.available).toBeUndefined();
    expect(productFormSchema.safeParse({ ...VALID, available: true }).success).toBe(
      true,
    );
  });

  it("rechaza available no booleano (switch del form)", () => {
    expect(
      productFormSchema.safeParse({ ...VALID, available: "si" }).success,
    ).toBe(false);
  });

  it("valida la dificultad contra el enum del contrato", () => {
    expect(
      productFormSchema.safeParse({ ...VALID, difficulty: "extremo" }).success,
    ).toBe(false);
  });
});

describe("productFormSchema — sabores (US-SAB-01)", () => {
  const variant = (name: string, extras = [] as typeof VALID.recipe) => ({
    name,
    available: true,
    extras,
  });

  function messages(input: unknown): string[] {
    const result = productFormSchema.safeParse(input);
    return result.success ? [] : result.error.issues.map((issue) => issue.message);
  }

  it("acepta un producto con sabores y extras distintos de la base", () => {
    const result = productFormSchema.safeParse({
      ...VALID,
      variants: [
        { ...variant("Chocolate", [{ ingredient_id: "cacao", qty: 50, unit: "g" }]), id: "v1" },
        variant("Limón"),
      ],
    });
    expect(result.success).toBe(true);
  });

  it("acepta un producto sin sabores (variants vacío o ausente)", () => {
    expect(productFormSchema.safeParse({ ...VALID, variants: [] }).success).toBe(true);
    expect(productFormSchema.safeParse(VALID).success).toBe(true);
  });

  it("rechaza 11 sabores", () => {
    const variants = Array.from({ length: 11 }, (_, i) => variant(`Sabor ${i}`));
    expect(messages({ ...VALID, variants })).toContain("Máximo 10 sabores");
  });

  it("rechaza nombres vacíos, de 1 carácter y de más de 40", () => {
    expect(productFormSchema.safeParse({ ...VALID, variants: [variant("  ")] }).success).toBe(false);
    expect(messages({ ...VALID, variants: [variant("C")] })).toContain(
      "El sabor necesita al menos 2 caracteres",
    );
    expect(messages({ ...VALID, variants: [variant("a".repeat(41))] })).toContain(
      "Máximo 40 caracteres por sabor",
    );
  });

  it("rechaza sabores repetidos sin importar mayúsculas", () => {
    expect(
      messages({ ...VALID, variants: [variant("Chocolate"), variant("chocolate")] }),
    ).toContain("Ese sabor ya está cargado");
  });

  it("rechaza un extra que repite un insumo de la base (PS5)", () => {
    const result = productFormSchema.safeParse({
      ...VALID,
      variants: [variant("Chocolate", [{ ingredient_id: "harina", qty: 10, unit: "g" }])],
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].message).toBe("Ese insumo ya está en la receta base");
      expect(result.error.issues[0].path).toEqual(["variants", 0, "extras", 0, "ingredient_id"]);
    }
  });

  it("rechaza un insumo repetido dentro de los extras del sabor", () => {
    expect(
      messages({
        ...VALID,
        variants: [
          variant("Chocolate", [
            { ingredient_id: "cacao", qty: 10, unit: "g" },
            { ingredient_id: "cacao", qty: 20, unit: "g" },
          ]),
        ],
      }),
    ).toContain("Ese insumo ya está en los extras del sabor");
  });

  it("rechaza base más extras por encima de 30 insumos (PS5)", () => {
    const recipe = Array.from({ length: 20 }, (_, i) => ({
      ingredient_id: `base-${i}`,
      qty: 1,
      unit: "g" as const,
    }));
    const extras = Array.from({ length: 11 }, (_, i) => ({
      ingredient_id: `extra-${i}`,
      qty: 1,
      unit: "g" as const,
    }));
    expect(messages({ ...VALID, recipe, variants: [variant("Chocolate", extras)] })).toContain(
      "La receta base más los extras admite como máximo 30 insumos",
    );
    expect(
      productFormSchema.safeParse({
        ...VALID,
        recipe,
        variants: [variant("Chocolate", extras.slice(0, 10))],
      }).success,
    ).toBe(true);
  });

  it("rechaza campos desconocidos en un sabor (extra=forbid)", () => {
    expect(
      productFormSchema.safeParse({
        ...VALID,
        variants: [{ ...variant("Chocolate"), price: 100 }],
      }).success,
    ).toBe(false);
  });
});
