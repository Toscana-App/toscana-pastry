import { apiFetch, apiPath } from "@/lib/api";
import type {
  PriceBreakdown,
  PreviewLineItem,
  ProductCreateInput,
  ProductDeleteImpact,
  ProductDetail,
  ProductImageResponse,
  ProductCategoriesResponse,
  ProductListParams,
  ProductListResponse,
  ProductTagsResponse,
  ProductUpdateInput,
  VariantNamesResponse,
} from "./types";

const BASE = "/products";

export const productsService = {
  list(params: ProductListParams = {}): Promise<ProductListResponse> {
    const query = new URLSearchParams();
    if (params.q) query.set("q", params.q);
    if (params.category) query.set("category", params.category);
    for (const tag of params.tags ?? []) query.append("tags", tag);
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return apiFetch<ProductListResponse>(`${BASE}${qs ? `?${qs}` : ""}`);
  },

  getDetail(id: string): Promise<ProductDetail> {
    return apiFetch<ProductDetail>(BASE + apiPath`/${id}`);
  },

  listTags(): Promise<ProductTagsResponse> {
    return apiFetch<ProductTagsResponse>(`${BASE}/tags`);
  },

  listVariantNames(): Promise<VariantNamesResponse> {
    return apiFetch<VariantNamesResponse>(`${BASE}/variants`);
  },

  listCategories(): Promise<ProductCategoriesResponse> {
    return apiFetch<ProductCategoriesResponse>(`${BASE}/categories`);
  },

  create(input: ProductCreateInput): Promise<ProductDetail> {
    return apiFetch<ProductDetail>(BASE, {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  update(id: string, input: ProductUpdateInput): Promise<ProductDetail> {
    return apiFetch<ProductDetail>(BASE + apiPath`/${id}`, {
      method: "PATCH",
      body: JSON.stringify(input),
    });
  },

  remove(id: string): Promise<ProductDeleteImpact | null> {
    return apiFetch<ProductDeleteImpact | void>(BASE + apiPath`/${id}`, {
      method: "DELETE",
    }).then((body) => (body ?? null) as ProductDeleteImpact | null);
  },

  uploadImage(id: string, file: File): Promise<ProductImageResponse> {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<ProductImageResponse>(BASE + apiPath`/${id}/image`, {
      method: "POST",
      body: form,
    });
  },

  removeImage(id: string): Promise<void> {
    return apiFetch<void>(BASE + apiPath`/${id}/image`, { method: "DELETE" });
  },

  preview(
    lineItems: PreviewLineItem[],
    prepMinutes: number,
  ): Promise<PriceBreakdown> {
    return apiFetch<PriceBreakdown>("/pricing/preview", {
      method: "POST",
      body: JSON.stringify({
        line_items: lineItems,
        prep_minutes: prepMinutes,
      }),
    });
  },
};
