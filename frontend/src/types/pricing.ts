import type { Allergen } from "@/modules/allergens/allergens";

export type Audience = "revendedores" | "consumidor_final";

export interface Product {
  id: string;
  name: string;
  category: string;
  description: string;
  image_url: string | null;
  image_placeholder: string | null;
  price: string;
  price_per_serving: string | null;
  complete: boolean;
  tags: string[];
  /** Flavors ("sabores") of the product; with any, `price` is the cheapest one. */
  variant_count?: number;
  /** False when every flavor is turned off: listed as "Sin stock" (PS4). */
  sellable?: boolean;
  /** Allergens it contains (US-RES-01); absent on older responses. */
  allergens?: Allergen[];
  /** False until the admin reviews the allergens (PR1). */
  allergens_reviewed?: boolean;
}

/** A flavor as the store sells it: only the audience's own price. */
export interface StoreVariant {
  id: string;
  name: string;
  price: string;
  /** False when there is no stock for one unit (PS6). */
  available: boolean;
}

export interface StoreProductDetail {
  id: string;
  name: string;
  category: string;
  description: string;
  image_url: string | null;
  image_placeholder: string | null;
  price: string;
  servings: number;
  prep_time_min: number;
  tags: string[];
  variants?: StoreVariant[];
  allergens?: Allergen[];
  allergens_reviewed?: boolean;
}
