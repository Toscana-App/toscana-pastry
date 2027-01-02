import { describe, expect, it } from "vitest";
import { stepsFor } from "./checkoutTypes";

const titles = (mode: Parameters<typeof stepsFor>[0]) => stepsFor(mode).map((s) => s.title);

describe("stepsFor", () => {
  it("asks for the delivery mode before the address", () => {
    expect(titles("delivery")).toEqual(["Contacto", "Entrega", "Dirección", "Pago", "Confirmar"]);
  });

  it("skips the address step for pickup", () => {
    expect(titles("pickup")).toEqual(["Contacto", "Entrega", "Pago", "Confirmar"]);
  });

  it("shows the delivery steps before a mode is picked", () => {
    expect(titles(null)).toHaveLength(5);
  });
});
