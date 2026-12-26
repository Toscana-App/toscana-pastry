import type { Product, StoreVariant } from "@/types/pricing";
import type { CartResponse } from "@/types/orders";

export type Ga4Item = {
  item_id: string;
  item_name: string;
  price: number;
  quantity: number;
  currency: "ARS";
  /** Flavor ("sabor") name, for a product with flavors (US-SAB-03). */
  item_variant?: string;
};

export type VariantQty = { variant: StoreVariant; qty: number };

/** One GA4 item per flavor added, with the flavor's own price. */
export function variantCartItems(
  product: { id: string; name: string },
  lines: VariantQty[],
): Ga4Item[] {
  return lines.map(({ variant, qty }) => ({
    item_id: product.id,
    item_name: product.name,
    item_variant: variant.name,
    price: Number(variant.price),
    quantity: qty,
    currency: "ARS",
  }));
}

export function catalogItems(products: Product[]): Ga4Item[] {
  const items: Ga4Item[] = [];
  for (const product of products) {
    if (!product.price) continue;
    const price = Number(product.price);
    if (!Number.isFinite(price)) continue;
    items.push({
      item_id: product.id,
      item_name: product.name,
      price,
      quantity: 1,
      currency: "ARS",
    });
  }
  return items;
}

export function cartItems(cart: CartResponse): Ga4Item[] {
  return cart.items
    .filter((item) => item.available !== false)
    .map((item) => ({
      item_id: item.product_id,
      item_name: item.name,
      ...(item.variant_name ? { item_variant: item.variant_name } : {}),
      price: Number(item.unit_price),
      quantity: item.qty,
      currency: "ARS",
    }));
}

export function cartValue(cart: CartResponse): number {
  return Number(cart.total);
}
