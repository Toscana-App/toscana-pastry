
import { apiFetch, apiPath } from "@/lib/api";
import {
  CouponCreatePayload,
  CouponListResponse,
  CouponOut,
  CouponStatus,
  LeadCreatePayload,
  LeadListResponse,
  LeadOut,
} from "@/types/leads";


export async function createLead(
  payload: LeadCreatePayload
): Promise<{ id: string }> {
  return apiFetch("/leads", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchLeads(params: {
  q?: string;
  read?: boolean;
  customer_type?: string;
  page?: number;
  page_size?: number;
}): Promise<LeadListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.read !== undefined) {
    search.set("read", String(params.read));
  }
  if (params.customer_type) {
    search.set("customer_type", params.customer_type);
  }
  if (params.page) search.set("page", String(params.page));
  if (params.page_size) search.set("page_size", String(params.page_size));
  const qs = search.toString();
  return apiFetch(`/leads${qs ? `?${qs}` : ""}`);
}

export async function setLeadRead(
  leadId: string,
  read: boolean
): Promise<LeadOut> {
  return apiFetch(apiPath`/leads/${leadId}/read`, {
    method: "PATCH",
    body: JSON.stringify({ read }),
  });
}

export async function markAllLeadsRead(): Promise<{ updated: number }> {
  return apiFetch("/leads/read-all", { method: "POST" });
}


export async function fetchCoupons(
  page = 1,
  pageSize = 50
): Promise<CouponListResponse> {
  return apiFetch(apiPath`/coupons?page=${page}&page_size=${pageSize}`);
}

export async function createCoupon(
  payload: CouponCreatePayload
): Promise<CouponOut> {
  const res = await apiFetch<{ coupon: CouponOut }>("/coupons", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return res.coupon;
}

export async function updateCoupon(
  couponId: string,
  data: Partial<CouponCreatePayload>
): Promise<CouponOut> {
  const res = await apiFetch<{ coupon: CouponOut }>(
    apiPath`/coupons/${couponId}`,
    {
      method: "PATCH",
      body: JSON.stringify(data),
    }
  );
  return res.coupon;
}

export async function setCouponStatus(
  couponId: string,
  status: CouponStatus
): Promise<CouponOut> {
  return updateCoupon(couponId, { status });
}

export async function deleteCoupon(couponId: string): Promise<void> {
  await apiFetch(apiPath`/coupons/${couponId}`, { method: "DELETE" });
}
