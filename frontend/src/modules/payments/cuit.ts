const CUIT_WEIGHTS = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2] as const;

/**
 * True for a CUIT of 11 ASCII digits whose last digit matches the AFIP
 * check digit (mod 11). A result of 10 has no valid check digit.
 */
export function isValidCuit(value: string): boolean {
  if (!/^[0-9]{11}$/.test(value)) return false;
  const sum = CUIT_WEIGHTS.reduce((acc, weight, index) => acc + weight * Number(value[index]), 0);
  const rest = 11 - (sum % 11);
  const expected = rest === 11 ? 0 : rest;
  return expected !== 10 && expected === Number(value[10]);
}
