import { z } from "zod";
import { CANCEL_NOTE_MAX, CANCEL_REASONS } from "@/types/orders";


export const orderItemInputSchema = z.object({
  product_id: z.string().min(1, "Elegí un producto"),
  variant_id: z.string().min(1).max(36).nullable().optional(),
  qty: z
    .number({ message: "Cantidad inválida" })
    .int("Debe ser un entero")
    .min(1, "Mínimo 1")
    .max(99, "Máximo 99"),
  portions: z.number().int().min(1, "Mínimo 1").max(999, "Máximo 999").nullable(),
  note: z.string().max(200, "Máximo 200 caracteres"),
});

export type OrderItemInputValue = z.infer<typeof orderItemInputSchema>;

export const orderCreateSchema = z.object({
  customer_id: z.string().min(1, "Elegí un cliente"),
  date: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/, "Fecha inválida")
    .refine((d) => !Number.isNaN(Date.parse(d)), "Fecha inválida"),
  margin_pct: z
    .string()
    .regex(/^\d+(\.\d+)?$/, "Margen inválido")
    .refine((v) => Number(v) <= 200, "Máximo 200%")
    .nullable(),
  items: z
    .array(orderItemInputSchema)
    .min(1, "Al menos un ítem"),
});

export type OrderCreateValue = z.infer<typeof orderCreateSchema>;

/**
 * Order schema that also requires a flavor on every line whose product has
 * flavors (`variantProductIds`). The API rejects those lines with a 422 too;
 * this catches it before the request.
 */
export function orderCreateSchemaFor(variantProductIds: ReadonlySet<string>) {
  return orderCreateSchema.superRefine((value, ctx) => {
    value.items.forEach((item, idx) => {
      if (variantProductIds.has(item.product_id) && !item.variant_id) {
        ctx.addIssue({
          code: "custom",
          path: ["items", idx, "variant_id"],
          message: `Elegí un sabor en la línea ${idx + 1}`,
        });
      }
    });
  });
}

export const newCustomerSchema = z.object({
  name: z.string().trim().min(2, "Nombre muy corto").max(120),
  phone: z
    .string()
    .trim()
    .min(6, "Teléfono muy corto")
    .max(20)
    .regex(/^[0-9+\s-]+$/, "Solo dígitos"),
});

export type NewCustomerValue = z.infer<typeof newCustomerSchema>;

/** US-CAN-01: the customer's cancel form. Reason and note are optional. */
export const cancelOrderSchema = z.object({
  reason: z.enum(CANCEL_REASONS).nullable(),
  note: z.string().max(CANCEL_NOTE_MAX, `Máximo ${CANCEL_NOTE_MAX} caracteres`),
});

export type CancelOrderFormValues = z.infer<typeof cancelOrderSchema>;
