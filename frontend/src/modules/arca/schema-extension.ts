/**
 * Schemas de entrada de la extensión del módulo ARCA (es-AR).
 */
import { z } from "zod";
import { arcaTaxLineSchema } from "./schema";

const CUIT_RE = /^[0-9]{2}-?[0-9]{8}-?[0-9]$/;
const FECHA_RE = /^\d{4}-\d{2}-\d{2}$/;

/** PATCH /api/expected-invoices/:id */
export const arcaExpectedPatchSchema = z
  .object({
    categoryId: z.number().int().positive().nullable().optional(),
    notes: z.string().max(1000).nullable().optional(),
    emitterName: z.string().max(255).nullable().optional(),
    total: z.number().nonnegative().nullable().optional(),
  })
  .refine((d) => Object.values(d).some((v) => v !== undefined), {
    message: "Indicá al menos un campo para actualizar",
  });

export type ArcaExpectedPatchInput = z.infer<typeof arcaExpectedPatchSchema>;

/** POST /api/expected-invoices/:id/balance — agrega un miembro al grupo. */
export const arcaBalanceAddSchema = z.object({
  expectedId: z.number().int().positive(),
});

export type ArcaBalanceAddInput = z.infer<typeof arcaBalanceAddSchema>;

/** PATCH /api/expected-invoices/:id/balance — cambia el principal. */
export const arcaBalanceSetPrincipalSchema = z.object({
  newPrincipalId: z.number().int().positive(),
});

export type ArcaBalanceSetPrincipalInput = z.infer<typeof arcaBalanceSetPrincipalSchema>;

/**
 * POST /api/expected-invoices/:id/match — crea la factura desde ARCA + archivo.
 */
export const arcaMatchFromExpectedSchema = z.object({
  fileId: z.number().int().positive(),
  categoryId: z.number().int().positive().nullable().optional(),
  otherTaxLines: z.array(arcaTaxLineSchema).optional(),
});

export type ArcaMatchFromExpectedInput = z.infer<typeof arcaMatchFromExpectedSchema>;

/** POST /api/emisores y PATCH /api/emisores/:id */
export const arcaEmitterInputSchema = z.object({
  cuit: z
    .string()
    .trim()
    .max(13)
    .optional()
    .refine((v) => v === undefined || CUIT_RE.test(v), "CUIT inválido"),
  nombre: z.string().trim().min(1).max(255).optional(),
  razonSocial: z.string().trim().max(255).optional(),
  /** Coma-separado; el servidor lo convierte a array. */
  aliases: z.string().trim().max(500).optional(),
  tipoPersona: z.enum(["FISICA", "JURIDICA"]).optional(),
  active: z.boolean().optional(),
});

export type ArcaEmitterInput = z.infer<typeof arcaEmitterInputSchema>;

/** PATCH /api/emisores/:id — shape real del servidor (name/legalName/aliases[]). */
export const arcaEmitterUpdateSchema = z
  .object({
    name: z.string().trim().min(1).max(255).optional(),
    legalName: z.string().trim().max(255).nullish(),
    aliases: z.array(z.string().trim().max(255)).max(20).optional(),
    personType: z.enum(["FISICA", "JURIDICA"]).optional(),
    active: z.boolean().optional(),
  })
  .refine((v) => Object.keys(v).length > 0, "Indique al menos un campo para actualizar");

export type ArcaEmitterUpdate = z.infer<typeof arcaEmitterUpdateSchema>;

/** POST /api/reconciliation/tax-breakdown/:id/normalize y PUT .../ack */
export const arcaTaxBreakdownFingerprintSchema = z.object({
  arcaFingerprint: z.string().min(1).max(2000),
});

export type ArcaTaxBreakdownFingerprint = z.infer<typeof arcaTaxBreakdownFingerprintSchema>;

/** POST /api/reconciliation/tax-breakdown/complete */
export const arcaCompleteFromArcaSchema = z.object({
  invoiceIds: z.array(z.number().int().positive()).min(1).max(500),
});

export type ArcaCompleteFromArca = z.infer<typeof arcaCompleteFromArcaSchema>;

/** PUT /api/reconciliation/consistency/:invoiceId/ack */
export const arcaConsistencyAckKeySchema = z.object({
  field: z.enum(["category", "total", "date", "type"]),
  source: z.enum(["expected", "file"]),
});

/** PUT /api/reconciliation/consistency/:invoiceId/ack (con nota opcional). */
export const arcaConsistencyAckSchema = arcaConsistencyAckKeySchema.extend({
  note: z.string().trim().max(500).nullish(),
});

export type ArcaConsistencyAckKey = z.infer<typeof arcaConsistencyAckKeySchema>;
export type ArcaConsistencyAckInput = z.infer<typeof arcaConsistencyAckSchema>;

/** POST /api/reconciliation/consistency/:invoiceId/category — copia la
 * categoría de la factura a la entrada esperada o al archivo. */
export const arcaCopyCategorySchema = z.object({
  source: z.enum(["expected", "file"]),
});

export type ArcaCopyCategoryInput = z.infer<typeof arcaCopyCategorySchema>;

/** POST /api/invoices-known/category */
export const arcaKnownCategorySchema = z.object({
  expectedId: z.number().int().positive(),
  categoryId: z.number().int().positive(),
});

export type ArcaKnownCategoryInput = z.infer<typeof arcaKnownCategorySchema>;

/** POST /api/invoices/from-file/:fileId — alta de factura desde un archivo. */
export const arcaInvoiceFromFileSchema = z.object({
  source: z.enum(["extraction", "expected", "manual"]),
  expectedId: z.number().int().positive().optional(),
  data: z.object({
    cuit: z
      .string()
      .trim()
      .refine((v) => CUIT_RE.test(v), "CUIT inválido"),
    invoiceType: z.number().int().positive(),
    pointOfSale: z.number().int().positive(),
    invoiceNumber: z.number().int().positive(),
    issueDate: z.string().trim().max(10).refine((v) => FECHA_RE.test(v), "Fecha AAAA-MM-DD"),
    total: z.number().finite().nonnegative(),
    currency: z.enum(["ARS", "USD", "EUR"]).optional(),
    categoryId: z.number().int().positive().optional(),
  }),
});

export type ArcaInvoiceFromFileInput = z.infer<typeof arcaInvoiceFromFileSchema>;

/** GET /api/expected-invoices/search — parciales con scoring. */
export const arcaExpectedSearchSchema = z.object({
  cuit: z
    .string()
    .trim()
    .refine((v) => CUIT_RE.test(v), "CUIT inválido")
    .optional(),
  invoiceType: z.number().int().positive().optional(),
  pointOfSale: z.number().int().positive().optional(),
  invoiceNumber: z.number().int().positive().optional(),
  issueDate: z
    .string()
    .trim()
    .max(10)
    .refine((v) => FECHA_RE.test(v), "Fecha AAAA-MM-DD")
    .optional(),
  total: z.number().finite().nonnegative().optional(),
  limit: z.number().int().positive().max(100).optional(),
});

export type ArcaExpectedSearchParams = z.infer<typeof arcaExpectedSearchSchema>;
