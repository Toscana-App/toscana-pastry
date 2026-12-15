/**
 * Schemas de entrada de la extensión del módulo ARCA (es-AR).
 */
import { z } from "zod";
import { arcaTaxLineSchema } from "./schema";

const CUIT_RE = /^[0-9]{2}-?[0-9]{8}-?[0-9]$/;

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

/** POST /api/reconciliation/consistency/:invoiceId/category */
export const arcaCopyCategorySchema = z.object({
  categoryId: z.number().int().positive(),
});

export type ArcaCopyCategoryInput = z.infer<typeof arcaCopyCategorySchema>;

/** POST /api/invoices-known/category */
export const arcaKnownCategorySchema = z.object({
  expectedId: z.number().int().positive(),
  categoryId: z.number().int().positive(),
});

export type ArcaKnownCategoryInput = z.infer<typeof arcaKnownCategorySchema>;
