import { API_BASE_URL, apiFetch, ApiError, apiPath } from "@/lib/api";
import { downloadEndpoint } from "@/lib/download";
import type {
  Customer,
  CustomerCreateInput,
  CustomerListResponse,
  ExportFormat,
  InsufficientStockResponse,
  OrderCreatePayload,
  OrderDetail,
  OrderExportParams,
  OrderItemBreakdown,
  OrderListParams,
  OrderListResponse,
  OrderPreviewItem,
  OrderPreviewResponse,
  OrderStatus,
  OrderUpdatePayload,
  OrderItem,
  OrderItemInput,
  SnapshotLine,
  WhatsAppLink,
} from "./types";

const BASE = "/orders";
const CUSTOMERS = "/customers";

/**
 * O5/S7 — URL pública (mismo origen) del comprobante de un pedido.
 * Usada para preview inline (img) y apertura de PDF en pestaña nueva;
 * la apertura marca `receipt_viewed_at` del lado del backend (solo admin).
 */
export function receiptUrl(orderId: string): string {
  let base = "";
  try {
    base = new URL(API_BASE_URL).pathname; // p.ej. "/api/v1"
  } catch {
    base = "";
  }
  if (!base.startsWith("/")) base = "/" + base;
  return base + BASE + apiPath`/${orderId}/receipt`;
}


function breakdownOf(raw: Record<string, unknown>): OrderItemBreakdown {
  return {
    materials: raw.materials as number,
    waste: raw.waste as number,
    materials_con_merma: raw.materials_con_merma as number,
    labor: raw.labor as number,
    gas: raw.gas as number,
    base: raw.base as number,
    margin_pct: Number(raw.margin_pct),
    final: raw.final as number,
    rounded: raw.rounded as number,
  };
}

function linesOf(raws: unknown[]): SnapshotLine[] {
  return raws.map((raw) => {
    const l = raw as {
      ingredient_id: string;
      ingredient_name: string;
      qty: string;
      unit: string;
      cost: number;
      is_missing?: boolean;
    };
    return {
      ingredient_id: l.ingredient_id,
      ingredient_name: l.ingredient_name,
      qty: l.qty,
      unit: l.unit,
      cost: l.cost,
      is_missing: l.is_missing ?? false,
    };
  });
}

/** Request body of one order line; `variant_id` goes only when the line has a flavor. */
function itemBodyOf(i: OrderItemInput): Record<string, unknown> {
  return {
    product_id: i.product_id,
    ...(i.variant_id ? { variant_id: i.variant_id } : {}),
    qty: i.qty,
    ...(i.portions != null ? { portions: i.portions } : {}),
    note: i.note,
  };
}

function orderItemOf(raw: Record<string, unknown>): OrderItem {
  return {
    product_id: raw.product_id as string,
    product_name: raw.product_name as string,
    variant_id: (raw.variant_id as string | null | undefined) ?? null,
    variant_name: (raw.variant_name as string | null | undefined) ?? null,
    display_name: (raw.display_name as string | undefined) ?? (raw.product_name as string),
    qty: raw.qty as number,
    portions: raw.portions as number,
    note: raw.note as string,
    complete: raw.complete as boolean,
    missing_ingredients: raw.missing_ingredients as string[],
    price: breakdownOf(raw.price as Record<string, unknown>),
    lines: linesOf(raw.lines as unknown[]),
    rounded: raw.rounded as number,
  };
}

function previewItemOf(raw: Record<string, unknown>): OrderPreviewItem {
  return {
    product_id: raw.product_id as string,
    product_name: raw.product_name as string,
    variant_id: (raw.variant_id as string | null | undefined) ?? null,
    variant_name: (raw.variant_name as string | null | undefined) ?? null,
    display_name: (raw.display_name as string | undefined) ?? (raw.product_name as string),
    qty: raw.qty as number,
    portions: raw.portions as number,
    complete: raw.complete as boolean,
    missing_ingredients: raw.missing_ingredients as string[],
    price: breakdownOf(raw.price as Record<string, unknown>),
    lines: linesOf(raw.lines as unknown[]),
    rounded: raw.rounded as number,
  };
}

function detailOf(raw: Record<string, unknown>): OrderDetail {
  const customer = raw.customer as Record<string, unknown>;
  const rawInvoice = raw.invoice as Record<string, unknown> | null;
  return {
    id: raw.id as string,
    customer: {
      id: customer.id as string,
      name: customer.name as string,
      phone: customer.phone as string,
    },
    date: raw.date as string,
    status: raw.status as OrderStatus,
    margin_pct: raw.margin_pct == null ? null : Number(raw.margin_pct as string),
    items: (raw.items as unknown[]).map((i) => orderItemOf(i as Record<string, unknown>)),
    total: raw.total as number,
    paid: Boolean(raw.paid),
    whatsapp_sent_at: raw.whatsapp_sent_at as string | null,
    created_at: raw.created_at as string,
    updated_at: raw.updated_at as string,
    invoice: rawInvoice == null
      ? null
      : {
          numero: Number(rawInvoice.numero),
          cae: rawInvoice.cae as string,
          cae_vto: rawInvoice.cae_vto as string,
          pdf_url: rawInvoice.pdf_url as string,
        },
    payment_method: (raw.payment_method as string) ?? "cash",
    receipt_uploaded: Boolean(raw.receipt_uploaded),
    receipt_content_type: raw.receipt_content_type as string | null,
    receipt_uploaded_at: raw.receipt_uploaded_at as string | null,
    receipt_viewed_at: raw.receipt_viewed_at as string | null,
    cancel_requested: Boolean(raw.cancel_requested),
    cancelled_by: (raw.cancelled_by as OrderDetail["cancelled_by"] | undefined) ?? null,
    cancel_reason: (raw.cancel_reason as string | null | undefined) ?? null,
    cancel_note: (raw.cancel_note as string | null | undefined) ?? null,
  };
}

export const ordersService = {
  list(params: OrderListParams = {}): Promise<OrderListResponse> {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.customer_id) query.set("customer_id", params.customer_id);
    if (params.q) query.set("q", params.q);
    if (params.date_from) query.set("date_from", params.date_from);
    if (params.date_to) query.set("date_to", params.date_to);
    if (params.paid != null) query.set("paid", String(params.paid));
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return apiFetch<OrderListResponse>(`${BASE}${qs ? `?${qs}` : ""}`);
  },

  getDetail(id: string): Promise<OrderDetail> {
    return apiFetch<Record<string, unknown>>(BASE + apiPath`/${id}`).then(detailOf);
  },

  create(payload: OrderCreatePayload): Promise<OrderDetail> {
    return apiFetch<Record<string, unknown>>(BASE, {
      method: "POST",
      body: JSON.stringify({
        customer_id: payload.customer_id,
        date: payload.date,
        margin_pct: payload.margin_pct,
        items: payload.items.map(itemBodyOf),
      }),
    }).then(detailOf);
  },

  update(id: string, payload: OrderUpdatePayload): Promise<OrderDetail> {
    const body: Record<string, unknown> = {};
    if (payload.customer_id != null) body.customer_id = payload.customer_id;
    if (payload.date != null) body.date = payload.date;
    if (payload.margin_pct !== undefined) body.margin_pct = payload.margin_pct;
    if (payload.items != null) {
      body.items = payload.items.map(itemBodyOf);
    }
    return apiFetch<Record<string, unknown>>(BASE + apiPath`/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }).then(detailOf);
  },

  changeStatus(id: string, status: OrderStatus): Promise<OrderDetail> {
    return apiFetch<Record<string, unknown>>(BASE + apiPath`/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }).then(detailOf);
  },

  /** Drops the customer's cancellation request; the order stays `new`. */
  dismissCancelRequest(id: string): Promise<OrderDetail> {
    return apiFetch<Record<string, unknown>>(BASE + apiPath`/${id}/cancel-request/dismiss`, {
      method: "POST",
    }).then(detailOf);
  },

  markPaid(id: string): Promise<{ id: string; paid: boolean }> {
    return apiFetch<{ id: string; paid: boolean }>(BASE + apiPath`/${id}/paid`, {
      method: "PATCH",
      body: JSON.stringify({}),
    });
  },

  /** O5/S7 — Confirmar comprobante de transferencia (admin). Devuelve el detalle actualizado. */
  confirmReceipt(id: string): Promise<OrderDetail> {
    return apiFetch<Record<string, unknown>>(BASE + apiPath`/${id}/receipt/confirm`, {
      method: "POST",
    }).then(detailOf);
  },

  /** O5/S7 — Rechazar comprobante: cancela el pedido (admin). Devuelve el detalle actualizado. */
  rejectReceipt(id: string): Promise<OrderDetail> {
    return apiFetch<Record<string, unknown>>(BASE + apiPath`/${id}/receipt/reject`, {
      method: "POST",
    }).then(detailOf);
  },

  /** O5/S7 — Borrar comprobante de un pedido entregado (admin). 204 sin cuerpo. */
  deleteReceipt(id: string): Promise<void> {
    return apiFetch<void>(BASE + apiPath`/${id}/receipt`, { method: "DELETE" });
  },

  preview(items: OrderCreatePayload["items"], marginPct: string | null): Promise<OrderPreviewResponse> {
    return apiFetch<Record<string, unknown>>(`${BASE}/preview`, {
      method: "POST",
      body: JSON.stringify({
        margin_pct: marginPct,
        items: items.map(itemBodyOf),
      }),
    }).then((raw) => ({
      margin_pct: Number(raw.margin_pct as string),
      tenant_margin_pct: Number(raw.tenant_margin_pct as string),
      items: (raw.items as unknown[]).map((i) => previewItemOf(i as Record<string, unknown>)),
      total: raw.total as number,
    }));
  },

  whatsapp(id: string): Promise<WhatsAppLink> {
    return apiFetch<WhatsAppLink>(BASE + apiPath`/${id}/whatsapp-link`, {
      method: "POST",
    });
  },

  exportReport(params: OrderExportParams = {}, format: ExportFormat = "csv"): Promise<void> {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.paid != null) query.set("paid", String(params.paid));
    if (params.from) query.set("from", params.from);
    if (params.to) query.set("to", params.to);
    query.set("format", format);
    return downloadEndpoint(`${BASE}/export?${query.toString()}`, `pedidos.${format}`);
  },
};

export const customersService = {
  list(q?: string, page = 1, page_size = 20): Promise<CustomerListResponse> {
    const query = new URLSearchParams();
    if (q) query.set("q", q);
    query.set("page", String(page));
    query.set("page_size", String(page_size));
    return apiFetch<CustomerListResponse>(`${CUSTOMERS}?${query.toString()}`);
  },

  async createWithAdoption(
    input: CustomerCreateInput,
  ): Promise<{ customer: Customer; adopted: boolean }> {
    try {
      const customer = await apiFetch<Customer>(CUSTOMERS, {
        method: "POST",
        body: JSON.stringify(input),
      });
      return { customer, adopted: false };
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        const existing = (e.payload as { existing?: Customer } | null)?.existing;
        if (existing) return { customer: existing, adopted: true };
      }
      throw e;
    }
  },

  async create(input: CustomerCreateInput): Promise<Customer> {
    const { customer } = await this.createWithAdoption(input);
    return customer;
  },

  updateAddress(id: string, delivery_address: string): Promise<Customer> {
    return apiFetch<Customer>(CUSTOMERS + apiPath`/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ delivery_address }),
    });
  },
};

export function insufficientStockOf(error: unknown): InsufficientStockResponse | null {
  if (error instanceof ApiError && error.status === 409) {
    const payload = error.payload as InsufficientStockResponse | null;
    if (payload && Array.isArray(payload.insufficient_stock)) {
      return {
        insufficient_stock: payload.insufficient_stock.map((i) => ({
          ingredient_id: i.ingredient_id,
          ingredient_name: i.ingredient_name,
          available: Number(i.available),
          required: Number(i.required),
        })),
      };
    }
  }
  return null;
}
