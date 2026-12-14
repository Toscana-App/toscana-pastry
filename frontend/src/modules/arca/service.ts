/**
 * Servicio del módulo de documentos ARCA.
 * Cliente directo de `arca-processor` (contenedor standalone, loopback 8200):
 * base y token vienen de NEXT_PUBLIC_ARCA_URL / NEXT_PUBLIC_ARCA_TOKEN.
 */
import { ArcaApiError } from "./errors";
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
      if (body.error) error = body.error;
    } catch {
      /* cuerpo no JSON */
    }
    throw new ArcaApiError(error, res.status);
  }
  return (await res.json()) as T;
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
        if (body.error) error = body.error;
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
  async qrPaste(fileId: number, input: ArcaQrPasteInput): Promise<unknown> {
    const parsed = arcaQrPasteSchema.parse(input);
    return arcaFetch(`/invoices/qr-paste/${fileId}`, {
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
};
