import { describe, expect, it } from "vitest";
import {
  composeBirthdate,
  isCalendarValid,
  isValidPhone,
  normalizePhone,
} from "./birthdate";

describe("composeBirthdate", () => {
  it("compone día/mes/año en ISO YYYY-MM-DD", () => {
    expect(composeBirthdate(30, 1, 1990)).toBe("1990-01-30");
  });

  it("rellana con ceros día y mes de un dígito", () => {
    expect(composeBirthdate(5, 3, 2001)).toBe("2001-03-05");
  });

  it("devuelve null si falta día", () => {
    expect(composeBirthdate(null, 3, 2001)).toBeNull();
  });

  it("devuelve null si falta mes", () => {
    expect(composeBirthdate(5, null, 2001)).toBeNull();
  });

  it("devuelve null si falta año", () => {
    expect(composeBirthdate(5, 3, null)).toBeNull();
  });

  it("devuelve null si el mes está fuera de rango", () => {
    expect(composeBirthdate(5, 13, 2001)).toBeNull();
    expect(composeBirthdate(5, 0, 2001)).toBeNull();
  });

  it("devuelve null si el día está fuera de rango", () => {
    expect(composeBirthdate(0, 3, 2001)).toBeNull();
    expect(composeBirthdate(32, 3, 2001)).toBeNull();
  });
});

describe("isCalendarValid", () => {
  it("acepta una fecha válida", () => {
    expect(isCalendarValid("1990-01-30")).toBe(true);
  });

  it("rechaza 30 de febrero", () => {
    expect(isCalendarValid("2024-02-30")).toBe(false);
  });

  it("rechaza 31 de abril", () => {
    expect(isCalendarValid("2024-04-31")).toBe(false);
  });

  it("rechaza 29 de febrero en año no bisiesto", () => {
    expect(isCalendarValid("2023-02-29")).toBe(false);
  });

  it("acepta 29 de febrero en año bisiesto", () => {
    expect(isCalendarValid("2024-02-29")).toBe(true);
  });

  it("rechaza mes 0 y mes 13", () => {
    expect(isCalendarValid("2024-00-10")).toBe(false);
    expect(isCalendarValid("2024-13-10")).toBe(false);
  });

  it("rechaza formato inválido", () => {
    expect(isCalendarValid("30-01-1990")).toBe(false);
    expect(isCalendarValid("1990-1-30")).toBe(false);
    expect(isCalendarValid("no-es-fecha")).toBe(false);
  });
});

describe("normalizePhone", () => {
  it("quita espacios y guiones", () => {
    expect(normalizePhone("0357 412-3456")).toBe("03574123456");
  });

  it("quita el + inicial y otros no dígitos", () => {
    expect(normalizePhone("+54 357 (412) 3456")).toBe("543574123456");
  });

  it("devuelve cadena vacía si no hay dígitos", () => {
    expect(normalizePhone("abc")).toBe("");
  });
});

describe("isValidPhone", () => {
  it("rechaza menos de 8 dígitos", () => {
    expect(isValidPhone("123")).toBe(false);
  });

  it("acepta 8 dígitos", () => {
    expect(isValidPhone("35712345")).toBe(true);
  });

  it("acepta 15 dígitos", () => {
    expect(isValidPhone("123456789012345")).toBe(true);
  });

  it("rechaza 16 dígitos", () => {
    expect(isValidPhone("1234567890123456")).toBe(false);
  });

  it("normaliza antes de validar", () => {
    expect(isValidPhone("0357 412-3456")).toBe(true);
  });
});