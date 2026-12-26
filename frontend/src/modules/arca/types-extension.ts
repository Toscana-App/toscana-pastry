/**
 * Tipos de la extensión del módulo ARCA (expected invoices, emisores,
 * categorías, conciliación, emitidos/known).
 * Mirror de los contratos de `arca-processor` (contracts/schemas.ts,
 * types/comprobante.ts, repositories).
 */

import type { ArcaInvoice } from "./types";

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
  legalName?: string | null;
  aliases: string[];
  personType?: "FISICA" | "JURIDICA" | null;
  active: boolean;
  totalInvoices: number;
  templateId?: number | null;
  configOverride?: unknown;
  createdAt?: string;
  updatedAt?: string;
}

export interface ArcaEmitterListResponse {
  count: number;
  emitters: ArcaEmitter[];
}

/** GET /api/emisores/:id — detalle con estadísticas agregadas. */
export interface ArcaEmitterStats {
  totalInvoices: number;
  totalFacturas: number;
  totalExpected: number;
  totalFiles: number;
  totalAmount: number | null;
  firstInvoiceDate: string | null;
  lastInvoiceDate: string | null;
}

export interface ArcaEmitterDetailResponse {
  emitter: ArcaEmitter;
  stats: ArcaEmitterStats;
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

/** Divergencia por campo entre la factura y la referencia (esperada o archivo). */
export type ArcaConsistencyField = "category" | "total" | "date" | "type";
export type ArcaConsistencySource = "expected" | "file";
export type ArcaDivergenceKind = "missing" | "different";
export type ArcaDivergenceValue = string | number | null;

export interface ArcaConsistencyDivergence {
  field: ArcaConsistencyField;
  source: ArcaConsistencySource;
  /** missing: la factura tiene valor y la entrada no. different: cualquier otra. */
  kind: ArcaDivergenceKind;
  invoiceValue: ArcaDivergenceValue;
  sourceValue: ArcaDivergenceValue;
  /** Diferencia aceptada cuyo fingerprint aún coincide con el valor actual. */
  acked: boolean;
  note: string | null;
}

export interface ArcaConsistencyResponse {
  success: boolean;
  divergences: ArcaConsistencyDivergence[];
}

/** Respuesta de ack / unack / copy-category (re-lee las divergencias). */
export interface ArcaConsistencyUpdateResponse {
  success: boolean;
  divergences: ArcaConsistencyDivergence[];
}

// ─── Conciliación de desglose impositivo ──────────────────────────────────

export type ArcaTaxReconciliationStatus = "completable" | "manual" | "ok" | "divergent";

export type ArcaTaxReconciliationReason =
  | "no_total"
  | "no_expected"
  | "arca_no_breakdown"
  | "arca_missing_breakdown"
  | "not_required"
  | "arca_sum_mismatch"
  | "arca_available"
  | "matches_arca"
  | "no_arca_reference"
  | "accepted"
  | "differs";

/** Concepto de bucket: línea de la factura vs desglose de ARCA. */
export type ArcaBucketConcept =
  | "NET_TAXED"
  | "VAT"
  | "NET_UNTAXED"
  | "EXEMPT"
  | "UNDISCRIMINATED"
  | "OTHER";

export interface ArcaBucketDiff {
  key: string;
  concept: ArcaBucketConcept;
  rate: number | null;
  invoice: number;
  arca: number;
  diff: number;
  matches: boolean;
}

export interface ArcaTaxBreakdownAck {
  arcaFingerprint: string;
  note: string | null;
  createdAt: string;
}

export interface ArcaTaxBreakdownLine {
  concept: string;
  rate: number | null;
  amount: number;
  label?: string | null;
}

export interface ArcaTaxReconciliationItem {
  invoiceId: number;
  issueDate: string;
  emitterCuit: string;
  emitterName: string | null;
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  total: number | null;
  currency: string;
  expectedInvoiceId: number | null;
  status: ArcaTaxReconciliationStatus;
  reason: ArcaTaxReconciliationReason;
  invoiceLines: ArcaTaxBreakdownLine[];
  arcaLines: ArcaTaxBreakdownLine[] | null;
  arcaFingerprint: string | null;
  buckets: ArcaBucketDiff[];
  ack: ArcaTaxBreakdownAck | null;
  ackStale: boolean;
  otherTaxesImplied: boolean;
  arcaSumsToTotal: boolean | null;
}

export interface ArcaTaxBreakdownListResponse {
  success: boolean;
  period: string;
  counts: Record<ArcaTaxReconciliationStatus, number>;
  items: ArcaTaxReconciliationItem[];
}

/** GET/PUT/POST .../tax-breakdown/:id — el servidor envuelve en {success, item}. */
export interface ArcaTaxBreakdownItemResponse {
  success: boolean;
  item: ArcaTaxReconciliationItem;
}

/** POST .../tax-breakdown/complete — "completar desde ARCA". */
export interface ArcaCompleteFromArcaResponse {
  success: boolean;
  applied: number[];
  skipped: Array<{ invoiceId: number; status: ArcaTaxReconciliationStatus; reason: ArcaTaxReconciliationReason }>;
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

// ─── Esperadas: contrato real del servidor (respuestas envueltas) ─────────

/** GET /api/expected-invoices/:id → {success, invoice} */
export interface ArcaExpectedGetResponse {
  success: boolean;
  invoice: ArcaExpectedInvoice;
}

/** GET /api/expected-invoices/:id/balance → {group} (null si no hay grupo) */
export interface ArcaBalanceGroupResponse {
  group: ArcaBalanceGroup | null;
}

/** POST /api/expected-invoices/:id/balance → {success, group, warnings?} */
export interface ArcaBalanceAddResult {
  success: boolean;
  group: ArcaBalanceGroup;
  warnings?: string[];
}

/** PATCH /api/expected-invoices/:id/balance → {success, group} */
export interface ArcaBalanceSetResult {
  success: boolean;
  group: ArcaBalanceGroup;
}

/** DELETE /api/expected-invoices/:id/balance[/:memberId] → {success, message} */
export interface ArcaBalanceMessageResult {
  success: boolean;
  message: string;
}

/** POST /api/expected-invoices/:id/match → 201 {success, invoice} (factura creada) */
export interface ArcaMatchFromExpectedResult {
  success: boolean;
  invoice: ArcaInvoice;
}

/** Lote de importación Excel (tabla import_batches). */
export interface ArcaImportBatch {
  id: number;
  filename: string;
  totalRows: number;
  importedRows: number;
  skippedRows: number | null;
  errorRows: number | null;
  importDate: string | null;
  notes: string | null;
}

/** POST /api/expected-invoices {action:'listBatches'} */
export interface ArcaBatchListResponse {
  success: boolean;
  batches: ArcaImportBatch[];
}

/** POST /api/expected-invoices {action:'getBatchStats'} */
export interface ArcaBatchStatsResponse {
  success: boolean;
  batch: ArcaImportBatch;
  statusCounts: Partial<ArcaExpectedStats>;
}

/** POST /api/expected-invoices/import — layout "Mis Comprobantes" (esperadas). */
export interface ArcaExpectedImportBatchResult {
  success: boolean;
  batchId: number;
  filename: string;
  totalRows: number;
  imported: number;
  updated: number;
  unchanged: number;
  emittersCreated: number;
  emittersExisting: number;
  errors: Array<{ row: number; error: string }>;
  withBreakdown: number;
  periods: string[];
}

/** POST /api/expected-invoices/import — layout "Emitidos" (va a issued_invoices). */
export interface ArcaIssuedImportResult {
  kind: "issued";
  success: boolean;
  filename: string;
  totalRows: number;
  created: number;
  updated: number;
  unchanged: number;
  errors: Array<{ row: number; error: string }>;
  periods: string[];
}

export type ArcaExpectedImportResult = ArcaExpectedImportBatchResult | ArcaIssuedImportResult;

/** GET /api/expected-invoices/search — parciales con scoring. */
export interface ArcaExpectedSearchCandidate {
  id: number;
  cuit: string;
  emitterName: string | null;
  issueDate: string;
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  total: number | null;
  categoryId: number | null;
  matchScore: number;
  matchedFields: string[];
}

export interface ArcaExpectedSearchResponse {
  success: boolean;
  candidates: ArcaExpectedSearchCandidate[];
}
