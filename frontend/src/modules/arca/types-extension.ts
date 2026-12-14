/**
 * Tipos de la extensión del módulo ARCA (expected invoices, emisores,
 * categorías, conciliación, emitidos/known).
 * Mirror de los contratos de `arca-processor` (contracts/schemas.ts,
 * types/comprobante.ts, repositories).
 */

// ─── Facturas esperadas ────────────────────────────────────────────────────

export type ArcaExpectedStatus = "pending" | "matched" | "balanced";

export interface ArcaExpectedInvoice {
  id: number;
  cuit: string;
  emitterName?: string | null;
  issueDate: string;
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  total?: number | null;
  currency?: string | null;
  status?: ArcaExpectedStatus;
  categoryId?: number | null;
  balancedWithId?: number | null;
  isBalanceGroupPrincipal?: boolean;
  notes?: string | null;
  otherTaxes?: number | null;
  batchId?: number | null;
}

export interface ArcaExpectedStats {
  pending: number;
  matched: number;
  balanced: number;
}

export interface ArcaExpectedListResponse {
  success: boolean;
  invoices: ArcaExpectedInvoice[];
  total: number;
  stats?: Partial<ArcaExpectedStats>;
}

// ─── Grupos de balance ─────────────────────────────────────────────────────

export interface ArcaBalanceGroupMember {
  id: number;
  cuit: string;
  emitterName: string | null;
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  total: number | null;
  issueDate: string;
  isPrincipal: boolean;
}

export interface ArcaBalanceGroup {
  principalId: number;
  members: ArcaBalanceGroupMember[];
  total: number;
  isBalanced: boolean;
}

// ─── Emisores ──────────────────────────────────────────────────────────────

export interface ArcaEmitter {
  cuit: string;
  name: string;
  displayName: string;
  legalName?: string;
  aliases: string[];
  personType?: "FISICA" | "JURIDICA" | null;
  active: boolean;
  firstInvoiceDate?: string | null;
  lastInvoiceDate?: string | null;
  totalInvoices: number;
  createdAt?: string;
  updatedAt?: string;
}

export interface ArcaEmitterListResponse {
  count: number;
  emitters: ArcaEmitter[];
}

// ─── Categorías ────────────────────────────────────────────────────────────

export interface ArcaCategory {
  id: number;
  key: string;
  description: string;
  active: boolean;
}

export interface ArcaCategoryListResponse {
  items: ArcaCategory[];
}

// ─── Consistencia (reconciliación por campo) ───────────────────────────────

/** Divergencia por campo entre la factura y la referencia de ARCA. */
export interface ArcaConsistencyDivergence {
  field: string;
  invoiceValue: unknown;
  expectedValue: unknown;
  [key: string]: unknown;
}

export interface ArcaConsistencyResponse {
  success: boolean;
  divergences: ArcaConsistencyDivergence[];
}

// ─── Conciliación de desglose impositivo ──────────────────────────────────

export type ArcaTaxReconciliationStatus = "completable" | "manual" | "ok" | "divergent";

export interface ArcaTaxReconciliationItem {
  invoiceId: number;
  issueDate: string | null;
  emitterCuit: string;
  emitterName?: string | null;
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  total: number | null;
  currency: string;
  expectedInvoiceId: number | null;
  status: ArcaTaxReconciliationStatus;
  reason: string;
  invoiceLines?: Array<{ concept: string; rate: number | null; amount: number }>;
  arcaLines?: Array<{ concept: string; rate: number | null; amount: number }>;
  buckets?: Record<string, number>;
  ack?: { at: string; by?: string | null } | null;
  ackStale?: boolean;
}

export interface ArcaTaxBreakdownListResponse {
  success: boolean;
  period: string;
  counts: Record<ArcaTaxReconciliationStatus, number>;
  items: ArcaTaxReconciliationItem[];
}

// ─── Emitidos / Known ──────────────────────────────────────────────────────

export interface ArcaIssuedInvoice {
  id: number;
  cuit?: string | null;
  issueDate: string;
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  total?: number | null;
  currency?: string | null;
  [key: string]: unknown;
}

export interface ArcaIssuedInvoicesResponse {
  success: boolean;
  count: number;
  invoices: ArcaIssuedInvoice[];
}

export interface ArcaKnownInvoicesResponse {
  count: number;
  items: Array<{
    source: "final" | "expected";
    id: number;
    cuit: string;
    issueDate: string;
    invoiceType: number | null;
    pointOfSale: number;
    invoiceNumber: number;
    total?: number | null;
    [key: string]: unknown;
  }>;
}

// ─── Desglose ARCA de una esperada ─────────────────────────────────────────

export interface ArcaBreakdownResponse {
  expectedId: number;
  total: number | null;
  invoiceType: number | null;
  currency: string;
  fixed: Array<{ concept: string; rate: number | null; amount: number }>;
  others: Array<{ concept: string; rate: number | null; amount: number }>;
  arcaOtherTaxes: number;
}

// ─── Import Excel (batches) ────────────────────────────────────────────────

export interface ArcaExcelBatch {
  id: number;
  fileName?: string;
  importedAt?: string;
  [key: string]: unknown;
}

// ─── Match desde esperada ──────────────────────────────────────────────────

export interface ArcaMatchResult {
  success: boolean;
  invoice: { id: number };
}

// ─── QR paste / alta de factura desde archivo (detalle) ────────────────────

/** POST /api/invoices/qr-paste/:fileId */
export interface ArcaQrPasteResult {
  success: boolean;
  extraction?: {
    confidence: number;
    data: {
      cuit?: string | null;
      date?: string | null;
      total?: number | null;
      invoiceType?: number | null;
      pointOfSale?: number | null;
      invoiceNumber?: number | null;
    };
  };
}

/** POST /api/invoices/from-file/:fileId — cuerpo del servicio. */
export interface ArcaInvoiceFromFileData {
  cuit: string;
  invoiceType: number;
  pointOfSale: number;
  invoiceNumber: number;
  issueDate: string; // YYYY-MM-DD
  total: number;
  currency?: string;
  categoryId?: number;
}

export interface ArcaInvoiceFromFileInput {
  source: "extraction" | "expected" | "manual";
  expectedId?: number;
  data: ArcaInvoiceFromFileData;
}

/** Respuesta de POST /api/invoices/from-file/:fileId */
export interface ArcaInvoiceFromFileResult {
  success: boolean;
  invoice?: {
    id: number;
    fullInvoiceNumber: string;
    emitterCuit: string;
    total: number | null;
    issueDate: string;
    filePath: string;
  };
}
