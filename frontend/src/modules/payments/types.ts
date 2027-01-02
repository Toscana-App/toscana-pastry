import type { PaymentMethod } from "@/types/orders";

/** Bank account the shop receives transfers in, as the admin loaded it. */
export interface TransferAccount {
  alias: string;
  /** CBU or CVU: 22 digits, no spaces. */
  cbu: string;
  holder_name: string;
  bank_name: string;
  /** Holder's CUIT: 11 digits, no dashes (the backend's `validate_cuit`). */
  holder_cuit: string;
}

/** `GET /payment-methods`: methods a signed-in customer can pick at checkout. */
export interface PaymentMethodsResponse {
  methods: PaymentMethod[];
  /** Present only when `transfer` is in `methods`. */
  transfer_account: TransferAccount | null;
}

/**
 * Transfer data of a pending order (`transfer_instructions` in the order
 * detail). The server sends it only for a transfer order in `new` with no
 * receipt yet; `amount` is the server's total minus discount.
 */
export interface TransferInstructions {
  account: TransferAccount;
  /** Money string from the backend, e.g. "12500.00". Copied as is. */
  amount: string;
  /** Order code the customer writes as the transfer's concept. */
  concept: string;
}
