/**
 * Tipos del módulo de documentos ARCA.
 * Mirror 1:1 de `arca-processor/shared/src/types/{domain,comprobante}.ts`
 * + formas de respuesta de los endpoints que consume el admin.
 */

// ─── Health ────────────────────────────────────────────────────────────────

export interface ArcaHealthResponse {
  status: string;
  backend: string;
  version: string;
}

// ─── Archivos (uploads) ────────────────────────────────────────────────────

export interface ArcaFileStats {
  total: number;
  uploaded: number;
  processed: number;
  pending: number;
  missing: number;
}

export interface ArcaFileInvoiceRef {
  id: number;
  emitterCuit: string;
  emitterName: string;
  fullInvoiceNumber: string | null;
  total: number | null;
  issueDate: string | null;
}

export interface ArcaFileStatus {
  /** id del registro en files (cuando existe en el DB; PR #156). */
  id?: number;
  fileName: string;
  fileSize?: number;
  uploadedAt?: string;
  exists: boolean;
  processed: boolean;
  invoice?: ArcaFileInvoiceRef;
  error?: string;
}

export interface ArcaFileListResponse {
  success: boolean;
  stats: ArcaFileStats;
  files: ArcaFileStatus[];
}

/** Registro completo de un archivo (GET /api/files/:id). */
export interface ArcaFileRecord {
  id: number;
  originalFilename: string;
  filePath: string;
  fileHash?: string | null;
  fileType?: string | null;
  status: "uploaded" | "processed";
  uploadDate?: string | null;
  extractedCuit?: string | null;
  extractedDate?: string | null;
  extractedTotal?: number | null;
  extractedType?: number | null;
  extractedPointOfSale?: number | null;
  extractedInvoiceNumber?: number | null;
  extractionConfidence?: number | null;
  extractionMethod?: string | null;
  extractionErrors?: string | null;
  linkedInvoiceId?: number | null;
  categoryId?: number | null;
}

// ─── Facturas ──────────────────────────────────────────────────────────────

export type ArcaCurrency = "ARS" | "USD" | "EUR";

export interface ArcaInvoice {
  id: number;
  emitterCuit: string;
  issueDate: string;
  /** Códigos de tipo de comprobante ARCA/AFIP (101, 601, 111, ...) o null. */
  invoiceType: number | null;
  pointOfSale: number;
  invoiceNumber: number;
  fullInvoiceNumber: string;
  total: number;
  currency: ArcaCurrency;
  fileId?: number;
  categoryId?: number;
  expectedInvoiceId?: number;
  createdAt: string;
}

export interface ArcaInvoiceListResponse {
  success: boolean;
  invoices: ArcaInvoice[];
}

/** Data extraída por el pipeline de extracción (PDF text → OCR → QR). */
export interface ArcaExtractionData {
  cuit?: string | null;
  emitterName?: string | null;
  date?: string | null;
  invoiceType?: number | null;
  documentKind?: string | null;
  pointOfSale?: number | null;
  invoiceNumber?: number | null;
  total?: number | null;
}

export interface ArcaExtractionResult {
  success: boolean;
  confidence: number;
  data: ArcaExtractionData;
  errors?: string[];
  method: string;
}

export interface ArcaUploadResponse {
  success: boolean;
  uploadedFiles: ArcaFileRecord[];
  errors: Array<{ filename: string; error: string }>;
}

export interface ArcaProcessResult {
  fileId: number;
  fileName: string;
  success: boolean;
  invoiceId?: number;
  result?: ArcaExtractionResult;
  error?: string;
}

export interface ArcaProcessResponse {
  success: boolean;
  results: ArcaProcessResult[];
}

// ─── Desglose impositivo (tax lines) ──────────────────────────────────────

export const ARCA_TAX_LINE_CONCEPTS = [
  "NET_TAXED",
  "NET_UNTAXED",
  "EXEMPT",
  "VAT",
  "VAT_PERCEPTION",
  "IIBB_PERCEPTION",
  "OTHER_TAXES",
  "UNDISCRIMINATED",
] as const;

export type ArcaTaxLineConcept = (typeof ARCA_TAX_LINE_CONCEPTS)[number];

export interface ArcaTaxLine {
  concept: ArcaTaxLineConcept;
  rate: number | null;
  amount: number;
  label: string | null;
}

export interface ArcaTaxLinesResponse {
  success: boolean;
  invoiceId: number;
  total: number;
  currency: string;
  lines: ArcaTaxLine[];
  sum: number;
  diff: number;
  complete: boolean;
}

// ─── Comprobantes (vista unificada) ────────────────────────────────────────

export interface ArcaComprobante {
  /** "factura:123" | "expected:456" | "file:789" */
  id: string;
  kind: "factura" | "expected" | "file";
  final: {
    id: number;
    cuit: string;
    emitterName?: string | null;
    issueDate: string | null;
    invoiceType: number | null;
    pointOfSale: number | null;
    invoiceNumber: number | null;
    total?: number | null;
    file?: string;
    filePath?: string;
    categoryId?: number | null;
    fileId?: number | null;
    expectedInvoiceId?: number | null;
  } | null;
  expected: {
    id: number;
    cuit: string;
    issueDate: string;
    invoiceType: number | null;
    pointOfSale: number;
    invoiceNumber: number;
    total?: number | null;
    status?: "pending" | "matched" | "balanced";
    categoryId?: number | null;
    balancedWithId?: number | null;
    isBalanceGroupPrincipal?: boolean;
  } | null;
  file: {
    id: number;
    originalFilename: string;
    filePath: string;
    status: "uploaded" | "processed";
    uploadDate?: string | null;
    linkedInvoiceId?: number | null;
  } | null;
  emitterCuit?: string | null;
  emitterName?: string | null;
  effectiveDate: string | null;
}

export interface ArcaComprobantesResponse {
  count: number;
  comprobantes: ArcaComprobante[];
}

// ─── Stats ─────────────────────────────────────────────────────────────────

export interface ArcaStatsTotals {
  count: number;
  total: number;
  vatRecoverableTotal: number;
  foreignCurrencyCount: number;
}

export interface ArcaCategoryStat {
  categoryId: number | null;
  categoryKey: string | null;
  categoryDescription: string | null;
  count: number;
  total: number;
}

export interface ArcaStatsSummary {
  period: { key: string; from: string; to: string };
  totals: ArcaStatsTotals;
  byCategory: ArcaCategoryStat[];
  byMonth: Array<{ month: string; categoryId: number | null; categoryKey: string | null; total: number }>;
  byLetter: Array<{ letter: string; vatRecoverable: boolean; count: number; total: number }>;
  /** Esperadas pendientes: indicador aparte, nunca parte de los totales. */
  pendingExpected: { count: number; total: number };
  [key: string]: unknown;
}
