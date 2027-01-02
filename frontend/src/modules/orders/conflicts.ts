import { ApiError } from "@/lib/api";

/**
 * Codes the backend sends in `detail` with a 409 when the order changed
 * under the customer, for example cancelled in another tab.
 */
const ORDER_CONFLICTS: Record<string, string> = {
  order_not_payable: "Este pedido ya no se puede pagar: se canceló o cambió de estado.",
  receipt_order_terminal: "Este pedido ya no acepta comprobantes: se canceló o ya se entregó.",
};

/** Spanish message for a 409 from a changed order, or `null` for anything else. */
export function orderConflictMessage(error: unknown): string | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null;
  const detail = (error.payload as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" && detail in ORDER_CONFLICTS ? ORDER_CONFLICTS[detail] : null;
}
