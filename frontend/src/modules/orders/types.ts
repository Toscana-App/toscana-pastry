
export const ORDER_STATUSES = [
  "new",
  "confirmed",
  "preparing",
  "pending_delivery",
  "delivered",
  "cancelled",
] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  new: "Nuevo",
  confirmed: "Confirmado",
  preparing: "Pendiente preparación",
  pending_delivery: "Pendiente entrega",
  delivered: "Entregado",
  cancelled: "Cancelado",
};

export const ALLOWED_TRANSITIONS: Record<OrderStatus, OrderStatus[]> = {
  new: ["confirmed"],
  confirmed: ["preparing", "cancelled"],
  preparing: ["pending_delivery", "cancelled"],
  pending_delivery: ["delivered"],
  delivered: [],
  cancelled: [],
};

export interface OrderItemInput {
  product_id: string;
  /** Flavor of the line; required by the API when the product has flavors. */
  variant_id?: string | null;
  qty: number;
  portions: number | null;
  note: string;
}

export interface OrderCreatePayload {
  customer_id: string;
  date: string;
  margin_pct: string | null;
  items: OrderItemInput[];
}

export type OrderUpdatePayload = Partial<Omit<OrderCreatePayload, "date">> & {
  date?: string;
};

export type CancelledBy = "customer" | "admin" | "system";

export interface OrderListItem {
  id: string;
  customer_name: string;
  customer_phone: string | null;
  date: string;
  status: OrderStatus;
  item_count: number;
  total: number;
  paid: boolean;
  created_at: string;
  payment_method: string;
  receipt_uploaded: boolean;
  receipt_content_type: string | null;
  receipt_uploaded_at: string | null;
  receipt_viewed_at: string | null;
  /** The customer asked to cancel (absent on responses before US-CAN-01). */
  cancel_requested?: boolean;
  cancelled_by?: CancelledBy | null;
  cancel_reason?: string | null;
  /** A payment came in after the cancellation (backend's rule). */
  paid_after_cancel?: boolean;
}

export interface WeeklyRange {
  from: string;
  to: string;
}

export interface WeeklyItem {
  id: string;
  customer: string;
  date: string;
  items_count: number;
  total: number;
  paid: boolean;
  payment_method: string;
}

export interface WeeklyTotals {
  amount: number;
  paid: number;
  unpaid: number;
}

/** Units of one product + flavor to prepare in the week (US-SAB-05). */
export interface WeeklyProductRow {
  product_id: string;
  product_name: string;
  variant_id: string | null;
  variant_name: string | null;
  display_name: string;
  qty: number;
  orders: number;
}

export interface WeeklySummary {
  week: WeeklyRange;
  items: WeeklyItem[];
  products: WeeklyProductRow[];
  totals: WeeklyTotals;
}

export type ExportFormat = "csv" | "pdf";

export interface OrderExportParams {
  status?: OrderStatus;
  paid?: boolean;
  from?: string;
  to?: string;
}

export interface OrderListResponse {
  items: OrderListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface OrderListParams {
  status?: OrderStatus;
  customer_id?: string;
  q?: string;
  date_from?: string;
  date_to?: string;
  paid?: boolean;
  page?: number;
  page_size?: number;
}

export interface OrderItemBreakdown {
  materials: number;
  waste: number;
  materials_con_merma: number;
  labor: number;
  gas: number;
  base: number;
  margin_pct: number;
  final: number;
  rounded: number;
}

export interface SnapshotLine {
  ingredient_id: string;
  ingredient_name: string;
  qty: string;
  unit: string;
  cost: number;
  is_missing: boolean;
}

export interface OrderItem {
  product_id: string;
  product_name: string;
  variant_id: string | null;
  variant_name: string | null;
  /** "Product · Flavor", or the product name when the line has no flavor. */
  display_name: string;
  qty: number;
  portions: number;
  note: string;
  complete: boolean;
  missing_ingredients: string[];
  price: OrderItemBreakdown;
  lines: SnapshotLine[];
  rounded: number;
}

export interface OrderCustomer {
  id: string;
  name: string;
  phone: string;
}

/**
 * Comprobante de facturación electrónica (ARCA) asociado al pedido. `null`
 * cuando el pedido aún no está facturado.
 */
export interface OrderInvoice {
  numero: number;
  cae: string;
  /** ISO datetime: vencimiento del CAE. */
  cae_vto: string;
  pdf_url: string;
}

export interface OrderDetail {
  id: string;
  customer: OrderCustomer;
  date: string;
  status: OrderStatus;
  margin_pct: number | null;
  items: OrderItem[];
  total: number;
  paid: boolean;
  whatsapp_sent_at: string | null;
  created_at: string;
  updated_at: string;
  /** Comprobante de facturación, si el pedido ya fue facturado. */
  invoice: OrderInvoice | null;
  payment_method: string;
  receipt_uploaded: boolean;
  receipt_content_type: string | null;
  receipt_uploaded_at: string | null;
  receipt_viewed_at: string | null;
  /** The customer asked to cancel and Toscana has not resolved it yet. */
  cancel_requested: boolean;
  cancelled_by: CancelledBy | null;
  cancel_reason: string | null;
  cancel_note: string | null;
  /** A payment came in after the cancellation (backend's rule). */
  paid_after_cancel?: boolean;
}

export interface OrderPreviewItem {
  product_id: string;
  product_name: string;
  variant_id: string | null;
  variant_name: string | null;
  display_name: string;
  qty: number;
  portions: number;
  complete: boolean;
  missing_ingredients: string[];
  price: OrderItemBreakdown;
  lines: SnapshotLine[];
  rounded: number;
}

export interface OrderPreviewResponse {
  margin_pct: number;
  tenant_margin_pct: number;
  items: OrderPreviewItem[];
  total: number;
}

export interface InsufficientStockItem {
  ingredient_id: string;
  ingredient_name: string;
  available: number;
  required: number;
}

export interface InsufficientStockResponse {
  insufficient_stock: InsufficientStockItem[];
}

export interface WhatsAppLink {
  url: string;
  message: string;
}

export interface Customer {
  id: string;
  name: string;
  phone: string;
  delivery_address?: string | null;
}

export interface CustomerCreateInput {
  name: string;
  phone: string;
  delivery_address?: string | null;
}

export interface CustomerListResponse {
  items: Customer[];
  total: number;
  page: number;
  page_size: number;
}

type CancelFields = {
  status: OrderStatus;
  paid: boolean;
  cancel_requested?: boolean;
  cancelled_by?: CancelledBy | null;
  /** The backend's rule: the payment came in after the cancellation. */
  paid_after_cancel?: boolean;
};

/** A cancellation request waits on the admin (the order is still `new`). */
export function hasPendingCancelRequest(order: CancelFields): boolean {
  return order.status === "new" && order.cancel_requested === true;
}

/**
 * A Mercado Pago payment came in after the order was cancelled (S8). The
 * backend decides: a payment made before an accepted request is not one.
 */
export function paidAfterCancel(order: CancelFields): boolean {
  return order.status === "cancelled" && order.paid_after_cancel === true;
}

/** Status text for the admin: who cancelled, when the order is cancelled. */
export function adminStatusLabel(order: CancelFields): string {
  if (order.status === "cancelled") {
    if (order.cancelled_by === "customer") return "Cancelado por el cliente";
    if (order.cancelled_by === "admin" && order.cancel_requested) {
      return "Cancelado a pedido del cliente";
    }
  }
  return ORDER_STATUS_LABELS[order.status];
}
