/**
 * Tipos de comprobante AFIP (estándar) para display.
 * Común a las vistas de documentos y comprobantes esperados.
 */
export const ARCA_INVOICE_TYPES: Record<number, string> = {
  101: "Factura A",
  102: "Factura B",
  103: "Factura C",
  111: "Nota de Débito A",
  112: "Nota de Débito B",
  121: "Nota de Crédito A",
  122: "Nota de Crédito B",
  501: "Recibo A",
  502: "Recibo B",
  601: "Crédito Fiscal A",
  602: "Crédito Fiscal B",
  603: "Crédito Fiscal C",
  701: "Comprobante de Pago A",
  702: "Comprobante de Pago B",
  703: "Comprobante de Pago C",
};

export function arcaInvoiceTypeLabel(type: number | null | undefined): string {
  if (type == null) return "—";
  return `${type} · ${ARCA_INVOICE_TYPES[type] ?? "desconocido"}`;
}
