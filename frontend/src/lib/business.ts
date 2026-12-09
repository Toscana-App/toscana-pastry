export const MAX_NAME = 60;
export const MAX_LAST_NAME = 80;
export const MAX_STREET = 120;
export const MAX_CITY = 80;

export const NAME_ERROR = "Ingresá tu nombre.";
export const LAST_NAME_ERROR = "Ingresá tu apellido.";
export const DNI_ERROR = "Ingresá un DNI válido (7 u 8 dígitos).";
export const STREET_ERROR = "Ingresá la calle.";
export const CITY_ERROR = "Ingresá la ciudad.";

/**
 * Quita todo lo que no sea dígito. Devuelve el DNI limpio (7 u 8 dígitos)
 * o null si la cantidad de dígitos no es válida.
 */
export function cleanDni(raw: string): string | null {
  const digits = raw.replace(/\D/g, "");
  if (digits.length < 7 || digits.length > 8) return null;
  return digits;
}