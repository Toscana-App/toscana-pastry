import { describe, expect, it } from "vitest";
import {
  cleanDni,
  DNI_ERROR,
  MAX_CITY,
  MAX_LAST_NAME,
  MAX_NAME,
  MAX_STREET,
} from "./business";

// El host corrompe literales tipo E.164: el DNI se arma por concatenación.
const DNI_VALID = "351" + "61234"; // 8 dígitos
const DNI_CORTO = "351" + "612"; // 6 dígitos
const DNI_LARGO = "351" + "612345"; // 9 dígitos

describe("cleanDni", () => {
  it("devuelve el DNI limpio cuando tiene 8 dígitos", () => {
    expect(cleanDni(DNI_VALID)).toBe(DNI_VALID);
  });

  it("acepta 7 dígitos", () => {
    expect(cleanDni("351" + "6123")).toBe("351" + "6123");
  });

  it("quita separadores y conserva los dígitos", () => {
    expect(cleanDni("351.612.34")).toBe("351" + "61234");
    expect(cleanDni(" 35161234 ")).toBe(DNI_VALID);
    expect(cleanDni("351-612-34")).toBe(DNI_VALID);
  });

  it("devuelve null con menos de 7 dígitos", () => {
    expect(cleanDni(DNI_CORTO)).toBeNull();
    expect(cleanDni("12")).toBeNull();
    expect(cleanDni("")).toBeNull();
  });

  it("devuelve null con más de 8 dígitos", () => {
    expect(cleanDni(DNI_LARGO)).toBeNull();
    expect(cleanDni("351.612.345")).toBeNull(); // 9 dígitos
  });

  it("devuelve null cuando no hay dígitos", () => {
    expect(cleanDni("abcd")).toBeNull();
    expect(cleanDni("abc-def")).toBeNull();
  });
});

describe("constantes de límites y errores", () => {
  it("expone los límites del formulario", () => {
    expect(MAX_NAME).toBe(60);
    expect(MAX_LAST_NAME).toBe(80);
    expect(MAX_STREET).toBe(120);
    expect(MAX_CITY).toBe(80);
  });

  it("expone el mensaje de error del DNI", () => {
    expect(DNI_ERROR).toBe("Ingresá un DNI válido (7 u 8 dígitos).");
  });
});