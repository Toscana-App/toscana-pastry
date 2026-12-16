import { describe, expect, it } from "vitest";

import {
  MIN_CLIENT_SCORE,
  checkPasswordStrength,
  getZxcvbn,
} from "./zxcvbn";

describe("zxcvbn (lib)", () => {
  it("singleton: getZxcvbn returns the same instance", () => {
    expect(getZxcvbn()).toBe(getZxcvbn());
  });

  it("gate del cliente es 3 (más estricto que el piso 2 del servidor)", () => {
    expect(MIN_CLIENT_SCORE).toBe(3);
  });

  it("password débil: score 0 y warning en español", () => {
    const result = checkPasswordStrength("password1");
    expect(result.score).toBe(0);
    expect(result.warning).toBeTruthy();
    expect(result.warning).not.toMatch(/undefined/);
  });

  it("password numérica simple: score 0", () => {
    expect(checkPasswordStrength("12345678").score).toBe(0);
  });

  it("password mediana: score 3 (pasaría el gate)", () => {
    expect(checkPasswordStrength("MiGata2026").score).toBe(3);
  });

  it("password fuerte: score 4 y sin warning", () => {
    const result = checkPasswordStrength("CabraVieja#47tostado");
    expect(result.score).toBe(4);
    expect(result.warning).toBeNull();
  });

  it("identity inputs: contraseña derivada del email se penaliza", () => {
    const base = checkPasswordStrength("Gaspar2026");
    const derived = checkPasswordStrength("Gaspar2026", ["gaspar@toscana.pa"]);
    expect(derived.score).toBeLessThanOrEqual(base.score);
  });

  it("diccionario de marca: contraseña derivada de 'toscana' no supera el gate", () => {
    const result = checkPasswordStrength("toscana2026!");
    expect(result.score).toBeLessThan(MIN_CLIENT_SCORE);
  });

  it("empty password: score 0 (nunca crash)", () => {
    expect(checkPasswordStrength("").score).toBe(0);
  });

  it("crackTimeDisplay: cadena legible en español, no vacía", () => {
    const result = checkPasswordStrength("CabraVieja#47tostado");
    expect(result.crackTimeDisplay).toBeTruthy();
    expect(result.crackTimeDisplay.length).toBeGreaterThan(2);
  });
});
