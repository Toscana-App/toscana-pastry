
import { ApiError, apiFetch } from "@/lib/api";
import type {
  CartBatchLine,
  CartLineError,
  CartLineErrorCode,
  CartResponse,
} from "@/types/orders";

export const CART_CHANGED_EVENT = "cart:changed";

function announceCartChanged(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(CART_CHANGED_EVENT));
  }
}

export async function fetchCart(): Promise<CartResponse> {
  return apiFetch<CartResponse>("/cart");
}

export async function addCartItem(
  product_id: string,
  qty: number
): Promise<CartResponse> {
  const cart = await apiFetch<CartResponse>("/cart/items", {
    method: "POST",
    body: JSON.stringify({ product_id, qty }),
  });
  announceCartChanged();
  return cart;
}

/**
 * Adds quantities per flavor of one product in one request (US-SAB-03).
 * The backend adds them to what the cart already holds, all or nothing.
 */
export async function addCartItems(
  product_id: string,
  lines: CartBatchLine[]
): Promise<CartResponse> {
  const cart = await apiFetch<CartResponse>("/cart/items/batch", {
    method: "POST",
    body: JSON.stringify({
      product_id,
      lines: lines.map(({ variant_id, qty }) => ({ variant_id, qty })),
    }),
  });
  announceCartChanged();
  return cart;
}

/** Sets the quantity of one line (product + flavor); it replaces, not adds. */
export async function setCartItemQty(
  product_id: string,
  variant_id: string | null,
  qty: number
): Promise<CartResponse> {
  const cart = await apiFetch<CartResponse>("/cart/items", {
    method: "POST",
    body: JSON.stringify({ product_id, variant_id, qty }),
  });
  announceCartChanged();
  return cart;
}

const CART_LINE_ERROR_CODES: readonly CartLineErrorCode[] = [
  "variant_required",
  "variant_not_allowed",
  "variant_not_found",
  "variant_not_available",
  "qty_limit_exceeded",
];

/** The `{code, variant_id}` of a 422 on one cart line, or null for any other error. */
export function cartLineErrorOf(error: unknown): CartLineError | null {
  if (!(error instanceof ApiError) || error.status !== 422) return null;
  const detail = (error.payload as { detail?: unknown } | null)?.detail;
  if (typeof detail !== "object" || detail === null) return null;
  const { code, variant_id } = detail as { code?: unknown; variant_id?: unknown };
  if (!CART_LINE_ERROR_CODES.includes(code as CartLineErrorCode)) return null;
  return {
    code: code as CartLineErrorCode,
    variant_id: typeof variant_id === "string" ? variant_id : null,
  };
}

/** Deletes one line (product + flavor); other flavors of the product stay. */
export async function removeCartLine(
  line_id: string
): Promise<CartResponse> {
  const cart = await apiFetch<CartResponse>(`/cart/items/${encodeURIComponent(line_id)}`, {
    method: "DELETE",
  });
  announceCartChanged();
  return cart;
}

export async function applyCoupon(code: string): Promise<CartResponse> {
  const cart = await apiFetch<CartResponse>("/cart/coupon", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
  announceCartChanged();
  return cart;
}

export async function removeCoupon(): Promise<CartResponse> {
  const cart = await apiFetch<CartResponse>("/cart/coupon", {
    method: "DELETE",
  });
  announceCartChanged();
  return cart;
}
