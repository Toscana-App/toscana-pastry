/**
 * Schemas de entrada del módulo ARCA (validación en la frontera).
 * Mensajes en es-AR.
 */
import { z } from "zod";

const CUIT_RE = /^[0-9]{2}-?[0-9]{8}-?[0-9]$/;
const FECHA_RE = /^\d{4}-\d{2}-\d{2}$/;

export const arcaProcessMethodSchema = z.enum(["ocr", "pdf_text", "qr"]);

/** POST /api/invoices/process */
export const arcaProcessSchema = z.object({
  fileIds: z.array(z.number().int().positive()).min(1, "Selecciona al menos un archivo"),
  /** Opcional: sin método el servidor aplica el pipeline auto (pdf_text → OCR → QR). */
  method: arcaProcessMethodSchema.optional(),
});

/** POST /api/invoices/qr-paste/:fileId */
export const arcaQrPasteSchema = z.object({
  qrUrl: z
    .string()
    .trim()
    .min(1, "Pegá la URL del QR")
    .refine((v) => v.startsWith("http://") || v.startsWith("https://"), "Debe ser una URL válida"),
});

/**
 * Alta/edición de factura (POST /api/invoices y PATCH /api/invoices/:id).
 * Todo opcional salvo que el endpoint lo exija (el servidor valida también).
 */
export const arcaInvoiceInputSchema = z.object({
  emitterCuit: z
    .string()
    .trim()
    .max(13)
    .optional()
    .refine((v) => v === undefined || CUIT_RE.test(v), "El CUIT debe tener 11 dígitos (XX-XXXXXXXX-X)"),
  issueDate: z
    .string()
    .trim()
    .max(10)
    .optional()
    .refine((v) => v === undefined || FECHA_RE.test(v), "Fecha en formato AAAA-MM-DD"),
  invoiceType: z.number().int().positive().nullable().optional(),
  pointOfSale: z.number().int().positive().optional(),
  invoiceNumber: z.number().int().positive().optional(),
  total: z.number().finite().nonnegative().optional(),
  currency: z.enum(["ARS", "USD", "EUR"]).optional(),
  categoryId: z.number().int().positive().nullable().optional(),
  expectedInvoiceId: z.number().int().positive().nullable().optional(),
});

export type ArcaProcessInput = z.infer<typeof arcaProcessSchema>;
export type ArcaQrPasteInput = z.infer<typeof arcaQrPasteSchema>;
export type ArcaInvoiceInput = z.infer<typeof arcaInvoiceInputSchema>;

// ─── Desglose impositivo ───────────────────────────────────────────────────

export const arcaTaxLineConceptSchema = z.enum([
  "NET_TAXED",
  "NET_UNTAXED",
  "EXEMPT",
  "VAT",
  "VAT_PERCEPTION",
  "IIBB_PERCEPTION",
  "OTHER_TAXES",
  "UNDISCRIMINATED",
]);

export const arcaTaxLineSchema = z.object({
  concept: arcaTaxLineConceptSchema,
  rate: z.number().finite().nullable().optional(),
  amount: z.number().finite().positive("El monto debe ser mayor a cero"),
  label: z.string().trim().max(100).nullable().optional(),
});

/** PUT /api/invoices/:id/tax-lines (reemplaza todo; [] lo borra). */
export const arcaTaxLinesSchema = z.object({
  lines: z.array(arcaTaxLineSchema).max(30, "Máximo 30 líneas"),
});

export type ArcaTaxLineInput = z.infer<typeof arcaTaxLineSchema>;
export type ArcaTaxLinesInput = z.infer<typeof arcaTaxLinesSchema>;
