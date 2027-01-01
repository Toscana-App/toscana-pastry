import type { Allergen } from "@/modules/allergens/allergens";

export const PRODUCT_DIFFICULTIES = ["simple", "intermedio", "complejo"] as const;
export type ProductDifficulty = (typeof PRODUCT_DIFFICULTIES)[number];

export const RECIPE_UNITS = ["kg", "g", "L", "ml", "unidad"] as const;
export type RecipeUnit = (typeof RECIPE_UNITS)[number];

// Same limits as the backend (domain/models.py). Shown on screen as "sabores".
export const MAX_RECIPE_LINES = 30;
export const MAX_PRODUCT_VARIANTS = 10;
export const VARIANT_NAME_MIN_LENGTH = 2;
export const VARIANT_NAME_MAX_LENGTH = 40;

export interface ProductListItem {
  id: string;
  name: string;
  category: string;
  price_final: number | null;
  price_per_serving: number | null;
  complete: boolean;
  available: boolean;
  image_url: string | null;
  image_placeholder: string | null;
  tags: string[];
  variant_count?: number;
  /** US-RES-01: what it contains and whether the admin reviewed it. */
  allergens?: Allergen[];
  allergens_reviewed?: boolean;
}

export interface ProductListResponse {
  items: ProductListItem[];
  total: number;
  page: number;
  page_size: number;
  categories: string[];
}

export interface ProductListParams {
  q?: string;
  category?: string;
  tags?: string[];
  page?: number;
  page_size?: number;
}

export interface ProductTagCount {
  name: string;
  count: number;
}

export interface ProductTagsResponse {
  tags: ProductTagCount[];
}

export interface ProductCategoryCount {
  name: string;
  count: number;
}

export interface ProductCategoriesResponse {
  categories: ProductCategoryCount[];
}

export interface PriceBreakdown {
  materials: number;
  waste: number;
  materials_con_merma: number;
  labor: number;
  gas: number;
  base: number;
  margin_pct: string;
  final: number;
  rounded: number;
}

export interface RecipeItemDetail {
  ingredient_id: string;
  ingredient_name: string;
  qty: string;
  unit: string;
  purchase_unit: string | null;
  price_per_unit: number | null;
  line_cost: number | null;
  missing: boolean;
}

export interface AudiencePrices {
  revendedores: number;
  consumidor_final: number;
}

export interface VariantDetail {
  id: string;
  name: string;
  available: boolean;
  position: number;
  extras: RecipeItemDetail[];
  complete: boolean;
  missing_ingredients: string[];
  price: PriceBreakdown | null;
  price_per_serving: number | null;
  prices: AudiencePrices | null;
}

export interface VariantNamesResponse {
  names: string[];
}

export interface ProductDetail {
  id: string;
  name: string;
  category: string;
  description: string;
  prep_time_min: number;
  servings: number;
  difficulty: string;
  complete: boolean;
  missing_ingredients: string[];
  available: boolean;
  image_url: string | null;
  image_placeholder: string | null;
  tags: string[];
  price: PriceBreakdown | null;
  price_per_serving: number | null;
  recipe: RecipeItemDetail[];
  variants?: VariantDetail[];
  allergens?: Allergen[];
  allergens_reviewed?: boolean;
}

export interface RecipeItemInput {
  ingredient_id: string;
  qty: number;
  unit: RecipeUnit;
}

export interface ProductCreateInput {
  name: string;
  category: string;
  description?: string;
  prep_time_min?: number;
  servings?: number;
  difficulty?: ProductDifficulty;
  tags?: string[];
  recipe: RecipeItemInput[];
  variants?: VariantInput[];
}

/** A variant as the admin sends it: keep `id` for an existing one, omit it to add. */
export interface VariantInput {
  id?: string;
  name: string;
  available: boolean;
  extras: RecipeItemInput[];
}

export interface ProductUpdateInput
  extends Partial<Omit<ProductCreateInput, "recipe">> {
  recipe?: RecipeItemInput[];
  available?: boolean;
  /** Saving them marks the product as reviewed (US-RES-01 S2). */
  allergens?: Allergen[];
}

export interface ProductImageResponse {
  image_url: string;
  image_placeholder: string | null;
}

export interface ProductDeleteImpact {
  impacted_orders: number;
}

export interface PreviewLineItem {
  qty: number;
  unit: string;
  price_per_purchase_unit: number;
  purchase_unit: string;
}
