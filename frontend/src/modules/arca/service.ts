/**
 * Servicio del módulo de documentos ARCA.
 * Cliente directo de `arca-processor` (contenedor standalone, loopback 8200):
 * base y token vienen de NEXT_PUBLIC_ARCA_URL / NEXT_PUBLIC_ARCA_TOKEN.
 */
import { ArcaApiError } from "./errors";
import {
  arcaBalanceAddSchema,
  arcaBalanceSetPrincipalSchema,
  arcaCompleteFromArcaSchema,
  arcaConsistencyAckKeySchema,
  arcaConsistencyAckSchema,
  arcaCopyCategorySchema,
  arcaEmitterInputSchema,
  arcaEmitterUpdateSchema,
  arcaExpectedPatchSchema,
  arcaExpectedSearchSchema,
  arcaInvoiceFromFileSchema,
  arcaKnownCategorySchema,
  arcaMatchFromExpectedSchema,
  arcaTaxBreakdownFingerprintSchema,
  type ArcaConsistencyAckInput,
  type ArcaConsistencyAckKey,
  type ArcaEmitterInput,
  type ArcaEmitterUpdate,
  type ArcaExpectedPatchInput,
  type ArcaExpectedSearchParams,
  type ArcaInvoiceFromFileInput,
  type ArcaKnownCategoryInput,
  type ArcaMatchFromExpectedInput,
} from "./schema-extension";
import {
  arcaInvoiceInputSchema,
  arcaProcessSchema,
  arcaQrPasteSchema,
  arcaTaxLinesSchema,
  type ArcaInvoiceInput,
  type ArcaProcessInput,
  type ArcaQrPasteInput,
  type ArcaTaxLinesInput,
} from "./schema";
import type {
  ArcaBalanceAddResult,
  ArcaBalanceGroup,
  ArcaBalanceGroupResponse,
  ArcaBalanceMessageResult,
  ArcaBalanceSetResult,
  ArcaBatchListResponse,
  ArcaBatchStatsResponse,
  ArcaBreakdownResponse,
  ArcaCategoryListResponse,
  ArcaConsistencyResponse,
  ArcaConsistencyUpdateResponse,
  ArcaEmitterListResponse,
  ArcaExpectedGetResponse,
  ArcaExpectedImportResult,
  ArcaExpectedInvoice,
  ArcaExpectedListResponse,
  ArcaExpectedSearchResponse,
  ArcaInvoiceFromFileResult,
  ArcaIssuedInvoicesResponse,
  ArcaKnownInvoicesResponse,
  ArcaMatchFromExpectedResult,
  ArcaQrPasteResult,
  ArcaCompleteFromArcaResponse,
  ArcaEmitter,
  ArcaEmitterDetailResponse,
  ArcaTaxBreakdownItemResponse,
  ArcaTaxBreakdownListResponse,
} from "./types-extension";
import type {
  ArcaComprobantesResponse,
  ArcaFileListResponse,
  ArcaFileRecord,
  ArcaHealthResponse,
  ArcaInvoice,
  ArcaInvoiceListResponse,
  ArcaProcessResponse,
  ArcaStatsSummary,
  ArcaTaxLinesResponse,
  ArcaUploadResponse,
} from "./types";

const ARCA_BASE = () => process.env.NEXT_PUBLIC_ARCA_URL ?? "http://localhost:8200/api";
const ARCA_TOKEN = () => process.env.NEXT_PUBLIC_ARCA_TOKEN ?? "";

interface ArcaErrorBody {
  success?: boolean;
  error?: string;
  /** Detalle de validación del processor (formatZodError): campo → mensajes. */
  details?: Record<string, string[]>;
}

/** Mensaje de error del processor, incluyendo el detalle de validación si viene. */
function arcaErrorMessage(body: ArcaErrorBody, fallback: string): string {
  let message = body.error ?? fallback;
  if (body.details) {
    const detail = Object.entries(body.details)
      .map(([field, messages]) => `${field}: ${messages.join(", ")}`)
      .join("; ");
    if (detail) message = `${message} (${detail})`;
  }
  return message;
}

async function arcaFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (ARCA_TOKEN()) headers.set("authorization", `Bearer ${ARCA_TOKEN()}`);
  if (init?.body && !headers.has("content-type")) headers.set("content-type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${ARCA_BASE()}${path}`, { ...init, headers });
  } catch {
    throw new ArcaApiError("El servicio de documentos ARCA no está disponible", 0, true);
  }

  if (!res.ok) {
    let error = `Error ${res.status}`;
    try {
      const body = (await res.json()) as ArcaErrorBody;
      error = arcaErrorMessage(body, error);
    } catch {
      /* cuerpo no JSON */
    }
    throw new ArcaApiError(error, res.status);
  }
  return (await res.json()) as T;
}

/** Fetch de un recurso binario (plantillas Excel, archivos). */
async function fetchBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  if (ARCA_TOKEN()) headers.set("authorization", `Bearer ${ARCA_TOKEN()}`);
  let res: Response;
  try {
    res = await fetch(`${ARCA_BASE()}${path}`, { headers });
  } catch {
    throw new ArcaApiError("El servicio de documentos ARCA no está disponible", 0, true);
  }
  if (!res.ok) throw new ArcaApiError(`Error ${res.status}`, res.status);
  return res.blob();
}

/** POST multipart con archivos (upload de Excel, etc.). */
async function uploadForm<T = unknown>(path: string, fields: Record<string, File | string>): Promise<T> {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) form.append(key, value);
  const headers = new Headers();
  if (ARCA_TOKEN()) headers.set("authorization", `Bearer ${ARCA_TOKEN()}`);
  let res: Response;
  try {
    res = await fetch(`${ARCA_BASE()}${path}`, { method: "POST", body: form, headers });
  } catch {
    throw new ArcaApiError("El servicio de documentos ARCA no está disponible", 0, true);
  }
  if (!res.ok) {
    let error = `Error ${res.status}`;
    try {
      const body = (await res.json()) as ArcaErrorBody;
      error = arcaErrorMessage(body, error);
    } catch {
      /* */
    }
    throw new ArcaApiError(error, res.status);
  }
  return res.json();
}

export const arcaService = {
  // ── Health ──────────────────────────────────────────────────────────────
  async health(): Promise<ArcaHealthResponse> {
    return arcaFetch<ArcaHealthResponse>("/_hono/health");
  },

  // ── Archivos ────────────────────────────────────────────────────────────
  async listFiles(): Promise<ArcaFileListResponse> {
    return arcaFetch<ArcaFileListResponse>("/files/");
  },

  async getFile(id: number): Promise<ArcaFileRecord> {
    return arcaFetch<ArcaFileRecord>(`/files/${id}`);
  },

  /**
   * Upload múltiple. `files` (pdf, jpg, png, tif, webp, heic...) y
   * opcionalmente categoryId. Máx 10 MB por archivo (lo valida el servidor).
   */
  async uploadFiles(files: File[], categoryId?: number): Promise<ArcaUploadResponse> {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    if (categoryId != null) form.append("categoryId", String(categoryId));
    // Sin content-type: el browser pone el multipart boundary.
    const res = await fetch(`${ARCA_BASE()}/invoices/upload`, {
      method: "POST",
      body: form,
      headers: ARCA_TOKEN() ? { authorization: `Bearer ${ARCA_TOKEN()}` } : {},
    });
    if (!res.ok) {
      let error = `Error ${res.status}`;
      try {
        const body = (await res.json()) as ArcaErrorBody;
        error = arcaErrorMessage(body, error);
      } catch {
        /* */
      }
      throw new ArcaApiError(error, res.status);
    }
    return (await res.json()) as ArcaUploadResponse;
  },

  async deleteFile(id: number): Promise<void> {
    await arcaFetch(`/files/${id}`, { method: "DELETE" });
  },

  /**
   * URL de descarga de un archivo por su ruta guardada (GET /api/files/*).
   */
  fileUrl(filePath: string): string {
    return `${ARCA_BASE()}/files/${encodeURIComponent(filePath)}`;
  },

  /**
   * URL del comprobante (factura/expected/file) para vista previa o descarga.
   */
  comprobanteFileUrl(kind: "factura" | "pending" | "file", id: number): string {
    return `${ARCA_BASE()}/comprobantes/${kind}:${id}/file`;
  },

  // ── Procesamiento (OCR / PDF text / QR) ────────────────────────────────
  async processFiles(input: ArcaProcessInput): Promise<ArcaProcessResponse> {
    const parsed = arcaProcessSchema.parse(input);
    return arcaFetch<ArcaProcessResponse>("/invoices/process", {
      method: "POST",
      body: JSON.stringify(parsed),
    });
  },

  /** Pega la URL del QR de AFIP para extraer los datos. */
  async qrPaste(fileId: number, input: ArcaQrPasteInput): Promise<ArcaQrPasteResult> {
    const parsed = arcaQrPasteSchema.parse(input);
    return arcaFetch<ArcaQrPasteResult>(`/invoices/qr-paste/${fileId}`, {
      method: "POST",
      body: JSON.stringify(parsed),
    });
  },

  /** Crea la factura a partir de un archivo (source: extraction/expected/manual). */
  async createInvoiceFromFile(
    fileId: number,
    input: ArcaInvoiceFromFileInput
  ): Promise<ArcaInvoiceFromFileResult> {
    const parsed = arcaInvoiceFromFileSchema.parse(input);
    return arcaFetch<ArcaInvoiceFromFileResult>(`/invoices/from-file/${fileId}`, {
      method: "POST",
      body: JSON.stringify(parsed),
    });
  },

  // ── Facturas ────────────────────────────────────────────────────────────
  async listInvoices(params?: { fileId?: number; expectedInvoiceId?: number }): Promise<ArcaInvoiceListResponse> {
    const qs = new URLSearchParams();
    if (params?.fileId != null) qs.set("fileId", String(params.fileId));
    if (params?.expectedInvoiceId != null) qs.set("expectedInvoiceId", String(params.expectedInvoiceId));
    const suffix = qs.size > 0 ? `?${qs.toString()}` : "";
    return arcaFetch<ArcaInvoiceListResponse>(`/invoices/${suffix}`);
  },

  async searchInvoices(q: string, limit = 20): Promise<ArcaInvoiceListResponse> {
    const qs = new URLSearchParams({ q, limit: String(Math.min(Math.max(limit, 1), 50)) });
    return arcaFetch<ArcaInvoiceListResponse>(`/invoices/search?${qs.toString()}`);
  },

  async getInvoice(id: number): Promise<ArcaInvoice> {
    return arcaFetch<ArcaInvoice>(`/invoices/${id}`);
  },

  async updateInvoice(id: number, input: ArcaInvoiceInput): Promise<ArcaInvoice> {
    const parsed = arcaInvoiceInputSchema.parse(input);
    return arcaFetch<ArcaInvoice>(`/invoices/${id}`, {
      method: "PATCH",
      body: JSON.stringify(parsed),
    });
  },

  async deleteInvoice(id: number): Promise<void> {
    await arcaFetch(`/invoices/${id}`, { method: "DELETE" });
  },

  async getTaxLines(id: number): Promise<ArcaTaxLinesResponse> {
    return arcaFetch<ArcaTaxLinesResponse>(`/invoices/${id}/tax-lines`);
  },

  async saveTaxLines(id: number, input: ArcaTaxLinesInput): Promise<ArcaTaxLinesResponse> {
    const parsed = arcaTaxLinesSchema.parse(input);
    return arcaFetch<ArcaTaxLinesResponse>(`/invoices/${id}/tax-lines`, {
      method: "PUT",
      body: JSON.stringify(parsed),
    });
  },

  // ── Comprobantes (vista unificada) ──────────────────────────────────────
  async listComprobantes(): Promise<ArcaComprobantesResponse> {
    return arcaFetch<ArcaComprobantesResponse>("/comprobantes/");
  },

  // ── Stats ───────────────────────────────────────────────────────────────
  async statsSummary(period?: string): Promise<ArcaStatsSummary> {
    const suffix = period ? `?period=${encodeURIComponent(period)}` : "";
    return arcaFetch<ArcaStatsSummary>(`/stats/summary${suffix}`);
  },

  // ── Facturas esperadas ──────────────────────────────────────────────────
  async listExpectedInvoices(params?: {
    status?: string | string[];
    batchId?: number;
    cuit?: string;
    limit?: number;
    offset?: number;
  }): Promise<ArcaExpectedListResponse> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", Array.isArray(params.status) ? params.status.join(",") : params.status);
    if (params?.batchId != null) qs.set("batchId", String(params.batchId));
    if (params?.cuit) qs.set("cuit", params.cuit);
    if (params?.limit != null) qs.set("limit", String(params.limit));
    if (params?.offset != null) qs.set("offset", String(params.offset));
    const suffix = qs.size > 0 ? `?${qs.toString()}` : "";
    return arcaFetch<ArcaExpectedListResponse>(`/expected-invoices/${suffix}`);
  },

  /** GET /expected-invoices/:id → {success, invoice}; devuelve la esperada. */
  async getExpectedInvoice(id: number): Promise<ArcaExpectedInvoice> {
    const res = await arcaFetch<ArcaExpectedGetResponse>(`/expected-invoices/${id}`);
    return res.invoice;
  },

  /** PATCH /expected-invoices/:id → {success, invoice}; devuelve la esperada actualizada. */
  async updateExpectedInvoice(id: number, input: ArcaExpectedPatchInput): Promise<ArcaExpectedInvoice> {
    const parsed = arcaExpectedPatchSchema.parse(input);
    const res = await arcaFetch<ArcaExpectedGetResponse>(`/expected-invoices/${id}`, {
      method: "PATCH",
      body: JSON.stringify(parsed),
    });
    return res.invoice;
  },

  /** Plantilla Excel de "Mis Comprobantes" (binario .xlsx). */
  async downloadExpectedTemplate(): Promise<Blob> {
    return fetchBlob("/expected-invoices/template");
  },

  /**
   * Import de Excel AFIP (Mis Comprobantes / Emitidos).
   * POST /api/expected-invoices/import (multipart, campo `file`).
   * Layout "Mis Comprobantes" → lote de esperadas; layout "Emitidos" → issued_invoices.
   */
  async importExpectedExcel(file: File): Promise<ArcaExpectedImportResult> {
    return uploadForm<ArcaExpectedImportResult>("/expected-invoices/import", { file });
  },

  /** Lotes de importación: POST /expected-invoices {action:'listBatches'}. */
  async listBatches(): Promise<ArcaBatchListResponse> {
    return arcaFetch<ArcaBatchListResponse>("/expected-invoices/", {
      method: "POST",
      body: JSON.stringify({ action: "listBatches" }),
    });
  },

  /** Stats de un lote: POST /expected-invoices {action:'getBatchStats', batchId}. */
  async getBatchStats(batchId: number): Promise<ArcaBatchStatsResponse> {
    return arcaFetch<ArcaBatchStatsResponse>("/expected-invoices/", {
      method: "POST",
      body: JSON.stringify({ action: "getBatchStats", batchId }),
    });
  },

  /**
   * Búsqueda parcial con scoring (GET /expected-invoices/search).
   * Sirve para elegir candidatos a match o a grupo de balance.
   */
  async searchExpectedInvoices(params: ArcaExpectedSearchParams): Promise<ArcaExpectedSearchResponse> {
    const parsed = arcaExpectedSearchSchema.parse(params);
    const qs = new URLSearchParams();
    if (parsed.cuit) qs.set("cuit", parsed.cuit);
    if (parsed.invoiceType != null) qs.set("type", String(parsed.invoiceType));
    if (parsed.pointOfSale != null) qs.set("pointOfSale", String(parsed.pointOfSale));
    if (parsed.invoiceNumber != null) qs.set("invoiceNumber", String(parsed.invoiceNumber));
    if (parsed.issueDate) qs.set("date", parsed.issueDate);
    if (parsed.total != null) qs.set("total", String(parsed.total));
    if (parsed.limit != null) qs.set("limit", String(parsed.limit));
    return arcaFetch<ArcaExpectedSearchResponse>(`/expected-invoices/search?${qs.toString()}`);
  },

  // ── Grupos de balance ───────────────────────────────────────────────────
  /** GET /expected-invoices/:id/balance → {group}; null si no hay grupo. */
  async getBalanceGroup(id: number): Promise<ArcaBalanceGroup | null> {
    const res = await arcaFetch<ArcaBalanceGroupResponse>(`/expected-invoices/${id}/balance`);
    return res.group;
  },

  /** POST /expected-invoices/:id/balance → {success, group, warnings?}. */
  async addBalanceMember(id: number, expectedId: number): Promise<ArcaBalanceAddResult> {
    return arcaFetch<ArcaBalanceAddResult>(`/expected-invoices/${id}/balance`, {
      method: "POST",
      body: JSON.stringify(arcaBalanceAddSchema.parse({ expectedId })),
    });
  },

  /** PATCH /expected-invoices/:id/balance → {success, group}. */
  async setBalancePrincipal(id: number, newPrincipalId: number): Promise<ArcaBalanceSetResult> {
    return arcaFetch<ArcaBalanceSetResult>(`/expected-invoices/${id}/balance`, {
      method: "PATCH",
      body: JSON.stringify(arcaBalanceSetPrincipalSchema.parse({ newPrincipalId })),
    });
  },

  /** DELETE /expected-invoices/:id/balance/:memberId → {success, message}. */
  async removeBalanceMember(id: number, memberId: number): Promise<ArcaBalanceMessageResult> {
    return arcaFetch<ArcaBalanceMessageResult>(`/expected-invoices/${id}/balance/${memberId}`, {
      method: "DELETE",
    });
  },

  /** DELETE /expected-invoices/:id/balance → {success, message}; libera todo el grupo. */
  async dissolveBalanceGroup(id: number): Promise<ArcaBalanceMessageResult> {
    return arcaFetch<ArcaBalanceMessageResult>(`/expected-invoices/${id}/balance`, {
      method: "DELETE",
    });
  },

  /** POST /expected-invoices/:id/match → 201 {success, invoice} (factura creada). */
  async matchFromExpected(id: number, input: ArcaMatchFromExpectedInput): Promise<ArcaMatchFromExpectedResult> {
    const parsed = arcaMatchFromExpectedSchema.parse(input);
    return arcaFetch<ArcaMatchFromExpectedResult>(`/expected-invoices/${id}/match`, {
      method: "POST",
      body: JSON.stringify(parsed),
    });
  },

  async getArcaBreakdown(id: number): Promise<ArcaBreakdownResponse> {
    return arcaFetch<ArcaBreakdownResponse>(`/expected-invoices/${id}/arca-breakdown`);
  },

  // ── Emisores ────────────────────────────────────────────────────────────
  async listEmitters(params?: { q?: string; cuit?: string; name?: string; limit?: number }): Promise<ArcaEmitterListResponse> {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.cuit) qs.set("cuit", params.cuit);
    if (params?.name) qs.set("name", params.name);
    if (params?.limit != null) qs.set("limit", String(params.limit));
    const suffix = qs.size > 0 ? `?${qs.toString()}` : "";
    return arcaFetch<ArcaEmitterListResponse>(`/emisores/${suffix}`);
  },

  async createEmitter(input: ArcaEmitterInput): Promise<{ emitter: ArcaEmitter }> {
    const parsed = arcaEmitterInputSchema.parse(input);
    return arcaFetch<{ emitter: ArcaEmitter }>(`/emisores/`, {
      method: "POST",
      body: JSON.stringify(parsed),
    });
  },

  async updateEmitter(
    cuit: string,
    input: ArcaEmitterUpdate
  ): Promise<{ success: boolean; message: string; emitter: ArcaEmitter }> {
    const parsed = arcaEmitterUpdateSchema.parse(input);
    return arcaFetch<{ success: boolean; message: string; emitter: ArcaEmitter }>(
      `/emisores/${encodeURIComponent(cuit)}`,
      { method: "PATCH", body: JSON.stringify(parsed) }
    );
  },

  /** Detalle del emisor con estadísticas agregadas (el :id es el CUIT). */
  async getEmitter(cuit: string): Promise<ArcaEmitterDetailResponse> {
    return arcaFetch<ArcaEmitterDetailResponse>(`/emisores/${encodeURIComponent(cuit)}`);
  },

  /** 409 si tiene comprobantes vinculados (la respuesta trae `reason`). */
  async deleteEmitter(cuit: string): Promise<void> {
    await arcaFetch(`/emisores/${encodeURIComponent(cuit)}`, { method: "DELETE" });
  },

  /** Archivos asociados a un emisor (GET /emisores/:cuit/archivos). */
  async listEmitterFiles(cuit: string): Promise<unknown> {
    return arcaFetch(`/emisores/${encodeURIComponent(cuit)}/archivos`);
  },

  /** Renombrado por lotes a paths canónicos. */
  async renameEmitterFiles(cuit: string, invoiceIds: number[]): Promise<unknown> {
    return arcaFetch(`/emisores/${encodeURIComponent(cuit)}/archivos/rename`, {
      method: "POST",
      body: JSON.stringify({ invoiceIds }),
    });
  },

  // ── Categorías ──────────────────────────────────────────────────────────
  async listCategories(): Promise<ArcaCategoryListResponse> {
    return arcaFetch<ArcaCategoryListResponse>("/categories/");
  },

  // ── Consistencia (divergencias por campo) ───────────────────────────────
  async getConsistency(invoiceId: number): Promise<ArcaConsistencyResponse> {
    return arcaFetch<ArcaConsistencyResponse>(`/reconciliation/consistency/${invoiceId}`);
  },

  /** Copia la categoría de la factura a la entrada esperada o al archivo. */
  async copyConsistencyCategory(
    invoiceId: number,
    source: "expected" | "file"
  ): Promise<ArcaConsistencyUpdateResponse> {
    return arcaFetch<ArcaConsistencyUpdateResponse>(
      `/reconciliation/consistency/${invoiceId}/category`,
      {
        method: "POST",
        body: JSON.stringify(arcaCopyCategorySchema.parse({ source })),
      }
    );
  },

  /** Reconoce una divergencia actual (ack) por campo+fuente, con nota opcional. */
  async acknowledgeConsistency(
    invoiceId: number,
    input: ArcaConsistencyAckInput
  ): Promise<ArcaConsistencyUpdateResponse> {
    return arcaFetch<ArcaConsistencyUpdateResponse>(
      `/reconciliation/consistency/${invoiceId}/ack`,
      {
        method: "PUT",
        body: JSON.stringify(arcaConsistencyAckSchema.parse(input)),
      }
    );
  },

  async removeConsistencyAck(
    invoiceId: number,
    input: ArcaConsistencyAckKey
  ): Promise<ArcaConsistencyUpdateResponse> {
    return arcaFetch<ArcaConsistencyUpdateResponse>(
      `/reconciliation/consistency/${invoiceId}/ack`,
      {
        method: "DELETE",
        body: JSON.stringify(arcaConsistencyAckKeySchema.parse(input)),
      }
    );
  },

  // ── Conciliación de desglose impositivo ─────────────────────────────────
  async listTaxBreakdownReconciliation(period?: string): Promise<ArcaTaxBreakdownListResponse> {
    const suffix = period ? `?period=${encodeURIComponent(period)}` : "";
    return arcaFetch<ArcaTaxBreakdownListResponse>(`/reconciliation/tax-breakdown${suffix}`);
  },

  /** Aplica el desglose de ARCA a las facturas elegibles (batch, máx. 500). */
  async completeTaxBreakdown(invoiceIds: number[]): Promise<ArcaCompleteFromArcaResponse> {
    const parsed = arcaCompleteFromArcaSchema.parse({ invoiceIds });
    return arcaFetch<ArcaCompleteFromArcaResponse>(
      `/reconciliation/tax-breakdown/complete`,
      { method: "POST", body: JSON.stringify(parsed) }
    );
  },

  async getTaxBreakdownInvoice(invoiceId: number): Promise<ArcaTaxBreakdownItemResponse> {
    return arcaFetch<ArcaTaxBreakdownItemResponse>(`/reconciliation/tax-breakdown/${invoiceId}`);
  },

  /** Re-lee la referencia y recalcula el estado (exige la huella vigente). */
  async normalizeTaxBreakdown(
    invoiceId: number,
    arcaFingerprint: string
  ): Promise<ArcaTaxBreakdownItemResponse> {
    const parsed = arcaTaxBreakdownFingerprintSchema.parse({ arcaFingerprint });
    return arcaFetch<ArcaTaxBreakdownItemResponse>(
      `/reconciliation/tax-breakdown/${invoiceId}/normalize`,
      { method: "POST", body: JSON.stringify(parsed) }
    );
  },

  /** Acepta la diferencia actual con ARCA (fingerprint vigente + nota opcional). */
  async acknowledgeTaxBreakdown(
    invoiceId: number,
    arcaFingerprint: string,
    note?: string | null
  ): Promise<ArcaTaxBreakdownItemResponse> {
    const parsed = arcaTaxBreakdownFingerprintSchema.parse({ arcaFingerprint });
    return arcaFetch<ArcaTaxBreakdownItemResponse>(
      `/reconciliation/tax-breakdown/${invoiceId}/ack`,
      { method: "PUT", body: JSON.stringify({ ...parsed, note }) }
    );
  },

  async removeTaxBreakdownAck(invoiceId: number): Promise<ArcaTaxBreakdownItemResponse> {
    return arcaFetch<ArcaTaxBreakdownItemResponse>(
      `/reconciliation/tax-breakdown/${invoiceId}/ack`,
      { method: "DELETE" }
    );
  },

  // ── Emitidos / Known ────────────────────────────────────────────────────
  async listIssuedInvoices(params?: { from?: string; to?: string }): Promise<ArcaIssuedInvoicesResponse> {
    const qs = new URLSearchParams();
    if (params?.from) qs.set("from", params.from);
    if (params?.to) qs.set("to", params.to);
    const suffix = qs.size > 0 ? `?${qs.toString()}` : "";
    return arcaFetch<ArcaIssuedInvoicesResponse>(`/issued-invoices/${suffix}`);
  },

  async listKnownInvoices(): Promise<ArcaKnownInvoicesResponse> {
    return arcaFetch<ArcaKnownInvoicesResponse>("/invoices-known/");
  },

  async setKnownInvoiceCategory(input: ArcaKnownCategoryInput): Promise<{ ok: boolean }> {
    const parsed = arcaKnownCategorySchema.parse(input);
    return arcaFetch<{ ok: boolean }>("/invoices-known/category", {
      method: "POST",
      body: JSON.stringify(parsed),
    });
  },
};
