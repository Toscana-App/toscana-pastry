import { apiFetch } from "@/lib/api";
import type { PaymentMethod } from "@/types/orders";
import type { PaymentMethodsResponse, TransferAccount } from "./types";

const KNOWN_METHODS: ReadonlySet<PaymentMethod> = new Set([
  "mercadopago",
  "cash",
  "transfer",
]);

function toTransferAccount(raw: unknown): TransferAccount | null {
  if (raw === null || typeof raw !== "object") return null;
  const value = raw as Record<string, unknown>;
  const fields = ["alias", "cbu", "holder_name", "bank_name", "holder_cuit"] as const;
  if (!fields.every((field) => typeof value[field] === "string")) return null;
  return {
    alias: value.alias as string,
    cbu: value.cbu as string,
    holder_name: value.holder_name as string,
    bank_name: value.bank_name as string,
    holder_cuit: value.holder_cuit as string,
  };
}

/**
 * Maps the raw response: unknown methods are dropped, and `transfer` is kept
 * only when the account data came with it, so the checkout never offers a
 * transfer it cannot show the account for.
 */
export function toPaymentMethods(raw: unknown): PaymentMethodsResponse {
  const body = (raw ?? {}) as { methods?: unknown; transfer_account?: unknown };
  const account = toTransferAccount(body.transfer_account);
  const listed = Array.isArray(body.methods) ? body.methods : [];
  const methods = listed.filter(
    (method): method is PaymentMethod =>
      typeof method === "string" &&
      KNOWN_METHODS.has(method as PaymentMethod) &&
      (method !== "transfer" || account !== null),
  );
  return {
    methods,
    transfer_account: methods.includes("transfer") ? account : null,
  };
}

export async function fetchPaymentMethods(): Promise<PaymentMethodsResponse> {
  return toPaymentMethods(await apiFetch<unknown>("/payment-methods"));
}
