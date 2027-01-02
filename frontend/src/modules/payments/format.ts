const CBU_GROUP = 4;

/** Shows a CBU/CVU in groups of 4 digits to read it; the copy keeps no spaces. */
export function formatCbu(cbu: string): string {
  const digits = cbu.replace(/\s+/g, "");
  const groups: string[] = [];
  for (let i = 0; i < digits.length; i += CBU_GROUP) {
    groups.push(digits.slice(i, i + CBU_GROUP));
  }
  return groups.join(" ");
}

const CUIT_LENGTH = 11;

/** Shows an 11-digit CUIT as XX-XXXXXXXX-X; any other value is shown as is. */
export function formatCuit(cuit: string): string {
  const digits = cuit.replace(/\D/g, "");
  if (digits.length !== CUIT_LENGTH) return cuit;
  return `${digits.slice(0, 2)}-${digits.slice(2, 10)}-${digits.slice(10)}`;
}
