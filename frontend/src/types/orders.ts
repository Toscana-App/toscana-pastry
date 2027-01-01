import type { TransferInstructions } from "@/modules/payments/types";

export type DeliveryMode = "delivery" | "pickup";

/**
 * The one name of each delivery mode in checkout, summary, My orders and
 * messages. The backend's domain keeps the same labels.
 */
export const DELIVERY_MODE_LABELS: Record<DeliveryMode, string> = {
  delivery: "Envío a domicilio",
  pickup: "Retiro en el local",
};

export type PaymentMethod = "mercadopago" | "cash" | "transfer";

export interface CartItemOut {
  /** One line per product + flavor (US-SAB-04): React key and DELETE target. */
  line_id: string;
  product_id: string;
  variant_id?: string | null;
  /** Flavor name; `name` stays the product's. */
  variant_name?: string | null;
  name: string;
  unit_price: string;
  qty: number;
  total: string;
  available?: boolean;
  issue?: string | null;
}

/** One flavor line of POST /cart/items/batch (US-SAB-03). */
export interface CartBatchLine {
  variant_id: string | null;
  qty: number;
}

/** Codes of the 422 `{code, variant_id}` the cart returns for one line. */
export type CartLineErrorCode =
  | "variant_required"
  | "variant_not_allowed"
  | "variant_not_found"
  | "variant_not_available"
  | "qty_limit_exceeded";

export interface CartLineError {
  code: CartLineErrorCode;
  variant_id: string | null;
}

/** Most quantity one cart line accepts (backend MAX_QTY). */
export const MAX_LINE_QTY = 999;
/** Most lines (product + flavor) the cart accepts (PS7). */
export const MAX_CART_LINES = 50;
/** Most flavor lines one batch accepts. */
export const MAX_BATCH_LINES = 10;

export interface CartCouponOut {
  code: string;
  type: string;
  value: string;
}

export interface CartResponse {
  audience: string;
  items: CartItemOut[];
  subtotal: string;
  total: string;
  discount_amount: string;
  coupon: CartCouponOut | null;
}

export interface Address {
  id: string;
  street_line_1: string;
  street_line_2: string | null;
  city: string | null;
  postal_code: string | null;
  province: string | null;
  phone: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface AddressListResponse {
  items: Address[];
}

export interface AddressEnvelope {
  address: Address;
}

export interface OrderItemOut {
  product_id: string;
  product_name: string;
  variant_id?: string | null;
  variant_name?: string | null;
  /** "Producto · Sabor", or the product name for an item without flavor. */
  display_name?: string;
  quantity: number;
  unit_price: string;
  portion_note: string;
  total: string;
}

export interface OrderDetail {
  id: string;
  code: string;
  customer_id: string;
  status: string;
  date: string;
  payment_method: PaymentMethod;
  delivery_mode: DeliveryMode;
  delivery_address: string | null;
  coupon_code: string | null;
  discount_amount: string | null;
  paid: boolean;
  payment_status: string | null;
  total: string;
  items: OrderItemOut[];
  created_at: string;
  receipt_uploaded: boolean;
  receipt_content_type: string | null;
  receipt_uploaded_at: string | null;
  receipt_viewed_at: string | null;
  /**
   * Where and how much to transfer. The server sends it only for a transfer
   * order in `new` with no current receipt; `null` (or absent on older
   * responses) otherwise.
   */
  transfer_instructions?: TransferInstructions | null;
  /** True while the customer's cancellation request waits on Toscana. */
  cancel_requested?: boolean;
  /** Who cancelled the order; `null` while it is not cancelled. */
  cancelled_by?: CancelledBy | null;
}

export type CancelledBy = "customer" | "admin" | "system";

/** Reasons the customer can give, as the backend's `Literal` accepts them. */
export const CANCEL_REASONS = [
  "Me equivoqué al pedir",
  "Cambié la fecha",
  "Otro motivo",
] as const;
export type CancelReason = (typeof CANCEL_REASONS)[number];
export const CANCEL_NOTE_MAX = 200;

/** Body of `POST /orders/mine/{code}/cancel`. */
export interface CancelOrderPayload {
  reason?: CancelReason;
  /** Only with "Otro motivo", up to `CANCEL_NOTE_MAX` characters. */
  note?: string;
}

/**
 * Whether cancelling is only a request Toscana reviews: an approved payment,
 * a Mercado Pago payment in progress, or a transfer receipt that was uploaded
 * and not rejected (PC1). Cash never counts. The backend decides; this only
 * picks the dialog's wording.
 */
export function cancelNeedsReview(
  order: Pick<OrderDetail, "paid" | "payment_method" | "payment_status" | "receipt_uploaded">,
): boolean {
  if (order.paid) return true;
  if (order.payment_method === "mercadopago") return order.payment_status === "pending";
  if (order.payment_method === "transfer") {
    return order.receipt_uploaded && order.payment_status !== "rejected";
  }
  return false;
}

export interface PortalOrderPayload {
  items: {
    product_id: string;
    /** Only on lines with a flavor; left out otherwise. */
    variant_id?: string;
    quantity: number;
    portion_note: string;
  }[];
  date: string;
  phone: string;
  delivery_mode: DeliveryMode;
  delivery_address: string | null;
  payment_method: PaymentMethod;
  coupon_code: string | null;
}

/** Name of a cart line as the cart shows it: "Producto · Sabor" with a flavor. */
export function cartLineName(item: Pick<CartItemOut, "name" | "variant_name">): string {
  return item.variant_name ? `${item.name} · ${item.variant_name}` : item.name;
}

/** Name of an order item: the backend's display_name, the product name for old orders. */
export function orderItemName(item: Pick<OrderItemOut, "product_name" | "display_name">): string {
  return item.display_name || item.product_name;
}

export function addressToLine(a: Address): string {
  const parts = [
    a.street_line_1,
    a.street_line_2,
    a.city,
    a.postal_code ? `CP ${a.postal_code}` : null,
    a.province,
  ].filter(Boolean);
  return parts.join(", ");
}
