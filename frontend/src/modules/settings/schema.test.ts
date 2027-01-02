import { describe, expect, it } from "vitest";
import { settingsSchema, transferAccountSchema } from "./schema";
import { SETTINGS_DEFAULTS, toFormValues } from "./types";

const valid = { ...SETTINGS_DEFAULTS };

describe("settingsSchema (RF-P5-01/06)", () => {
  it("acepta los valores por defecto de fábrica", () => {
    expect(settingsSchema.safeParse(valid).success).toBe(true);
  });

  it("respeta los rangos del contrato", () => {
    expect(settingsSchema.safeParse({ ...valid, hourly_rate: 0 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, hourly_rate: 100_001 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, margin_pct: 101 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, round_step: 0 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, round_step: 1001 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, urgent_surcharge_pct: -1 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, consumer_markup_pct: 101 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, consumer_markup_pct: -1 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, default_prep_minutes: 1441 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, default_servings: 0 }).success).toBe(false);
  });

  it("minutos y porciones son enteros", () => {
    expect(settingsSchema.safeParse({ ...valid, default_prep_minutes: 12.5 }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, default_servings: 2.5 }).success).toBe(false);
  });

  it("RF-P5-06: gas_pct debe ser 0 si include_gas está apagado", () => {
    const result = settingsSchema.safeParse({ ...valid, include_gas: false, gas_pct: 3 });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues.some((i) => i.path[0] === "gas_pct")).toBe(true);
    }
    expect(
      settingsSchema.safeParse({ ...valid, include_gas: false, gas_pct: 0 }).success,
    ).toBe(true);
  });

  it("RF-P5-06: waste_pct debe ser 0 si include_waste está apagado", () => {
    expect(
      settingsSchema.safeParse({ ...valid, include_waste: false, waste_pct: 3 }).success,
    ).toBe(false);
    expect(
      settingsSchema.safeParse({ ...valid, include_waste: false, waste_pct: 0 }).success,
    ).toBe(true);
  });

  it("rechaza dificultades fuera del contrato y campos desconocidos", () => {
    expect(settingsSchema.safeParse({ ...valid, default_difficulty: "dificil" }).success).toBe(false);
    expect(settingsSchema.safeParse({ ...valid, tenant_id: "x" }).success).toBe(false);
  });
});

describe("toFormValues", () => {
  it("convierte Money en centavos a pesos y Pct a number", () => {
    const form = toFormValues({
      hourly_rate: 300000,
      margin_pct: "30",
      round_step: 10000,
      include_labor: true,
      include_gas: true,
      gas_pct: "3",
      include_waste: false,
      waste_pct: "0",
      urgent_surcharge_pct: "20",
      consumer_markup_pct: "25",
      default_prep_minutes: 30,
      default_servings: 6,
      default_difficulty: "simple",
    });

    expect(form.hourly_rate).toBe(3000);
    expect(form.margin_pct).toBe(30);
    expect(form.round_step).toBe(100);
    expect(form.gas_pct).toBe(3);
    expect(form.consumer_markup_pct).toBe(25);
    expect(form.include_waste).toBe(false);
    expect(form.default_difficulty).toBe("simple");
  });
});

describe("transferAccountSchema", () => {
  const account = {
    alias: "toscana.ejemplo",
    cbu: "0000003110000000000120",
    holder_name: "Nombre del titular",
    bank_name: "Banco de ejemplo",
    holder_cuit: "20123456786",
  };

  it("accepts a valid account and lowercases the alias", () => {
    const parsed = transferAccountSchema.parse({ ...account, alias: "Toscana.Ejemplo" });
    expect(parsed.alias).toBe("toscana.ejemplo");
  });

  it("strips spaces from the CBU and dashes from the CUIT", () => {
    const parsed = transferAccountSchema.parse({
      ...account,
      cbu: "0000 0031 1000 0000 0001 20",
      holder_cuit: "20-12345678-6",
    });
    expect(parsed.cbu).toBe("0000003110000000000120");
    expect(parsed.holder_cuit).toBe("20123456786");
  });

  it("treats spaces and dashes the same in the CBU and the CUIT", () => {
    const parsed = transferAccountSchema.parse({
      ...account,
      cbu: "00000031-10000000000120",
      holder_cuit: "20 12345678 6",
    });
    expect(parsed.cbu).toBe("0000003110000000000120");
    expect(parsed.holder_cuit).toBe("20123456786");
  });

  it.each([
    ["an alias of 5 characters", { alias: "abcde" }],
    ["an alias of 21 characters", { alias: "a".repeat(21) }],
    ["an alias with an underscore", { alias: "toscana_ejemplo" }],
    ["a CBU of 21 digits", { cbu: "000000311000000000012" }],
    ["a CBU with a wrong check digit", { cbu: "0000003110000000000121" }],
    ["a CUIT of 10 digits", { holder_cuit: "2012345678" }],
    ["a CUIT with a wrong check digit", { holder_cuit: "20123456785" }],
    ["an empty holder", { holder_name: "  " }],
    ["an empty bank", { bank_name: "" }],
  ])("rejects %s", (_label, change) => {
    expect(transferAccountSchema.safeParse({ ...account, ...change }).success).toBe(false);
  });

  it("rejects extra fields", () => {
    expect(
      transferAccountSchema.safeParse({ ...account, updated_by: "x" }).success,
    ).toBe(false);
  });
});
