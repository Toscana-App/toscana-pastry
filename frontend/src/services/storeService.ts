import { apiFetch, apiPath } from "@/lib/api";
import type { Audience, Product, StoreProductDetail } from "@/types/pricing";

export interface StoreListResponse {
  audience: Audience;
  products: Product[];
  total: number;
  categories: string[];
}

export function fetchStoreList(
  audience: Audience,
  q?: string,
  tags: string[] = [],
): Promise<StoreListResponse> {
  const params = new URLSearchParams();
  params.set("audience", audience);
  if (q) params.set("q", q);
  for (const tag of tags) params.append("tags", tag);
  return apiFetch<StoreListResponse>(`/products?${params.toString()}`);
}

export function fetchStoreDetail(
  id: string,
  audience: Audience,
): Promise<StoreProductDetail> {
  return apiFetch<StoreProductDetail>(apiPath`/products/${id}?audience=${audience}`);
}
