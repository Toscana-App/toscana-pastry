import { z } from "zod";
import { isValidCbu } from "@/modules/payments/cbu";
import { isValidCuit } from "@/modules/payments/cuit";
import { DIFFICULTIES } from "./types";

export const settingsSchema = z
  .object({
    hourly_rate: z
      .number({ message: "Ingresá un valor por hora" })
      .min(0.01, "Mínimo 0,01")
      .max(100_000, "Máximo 100.000"),
    margin_pct: z
      .number({ message: "Ingresá un margen" })
      .min(0, "Mínimo 0")
      .max(100, "Máximo 100"),
    round_step: z
      .number({ message: "Ingresá un paso de redondeo" })
      .min(0.01, "Mínimo 0,01")
      .max(1000, "Máximo 1.000"),
    include_labor: z.boolean(),
    include_gas: z.boolean(),
    gas_pct: z
      .number({ message: "Ingresá un porcentaje" })
      .min(0, "Mínimo 0")
      .max(100, "Máximo 100"),
    include_waste: z.boolean(),
    waste_pct: z
      .number({ message: "Ingresá un porcentaje" })
      .min(0, "Mínimo 0")
      .max(100, "Máximo 100"),
    urgent_surcharge_pct: z
      .number({ message: "Ingresá un porcentaje" })
      .min(0, "Mínimo 0")
      .max(100, "Máximo 100"),
    consumer_markup_pct: z
      .number({ message: "Ingresá un markup" })
      .min(0, "Mínimo 0")
      .max(100, "Máximo 100"),
    default_prep_minutes: z
      .number({ message: "Ingresá los minutos" })
      .int("Tiene que ser un número entero")
      .min(0, "Mínimo 0")
      .max(1440, "Máximo 1440"),
    default_servings: z
      .number({ message: "Ingresá las porciones" })
      .int("Tiene que ser un número entero")
      .min(1, "Mínimo 1")
      .max(999, "Máximo 999"),
    default_difficulty: z.enum(DIFFICULTIES, { message: "Dificultad inválida" }),
  })
  .strict()
  .superRefine((value, ctx) => {
    if (!value.include_gas && value.gas_pct !== 0) {
      ctx.addIssue({
        code: "custom",
        path: ["gas_pct"],
        message: "Poné 0 o activá el cargo por gas",
      });
    }
    if (!value.include_waste && value.waste_pct !== 0) {
      ctx.addIssue({
        code: "custom",
        path: ["waste_pct"],
        message: "Poné 0 o activá la merma",
      });
    }
  });

export type SettingsValues = z.infer<typeof settingsSchema>;

/** Limits shared with the backend's `domain/bank_account.py` and admin schema. */
export const ALIAS_PATTERN = /^[a-z0-9.-]{6,20}$/;
export const HOLDER_NAME_MAX = 100;
export const BANK_NAME_MAX = 100;
const CUIT_PATTERN = /^[0-9]{11}$/;
/** Spaces and dashes are accepted in the CBU and the CUIT alike. */
const SEPARATORS = /[\s-]+/g;

export const transferAccountSchema = z
  .object({
    alias: z
      .string()
      .trim()
      .toLowerCase()
      .regex(ALIAS_PATTERN, "De 6 a 20 caracteres: letras, números, punto o guion."),
    cbu: z
      .string()
      .transform((value) => value.replace(SEPARATORS, ""))
      .refine(isValidCbu, "Revisá el CBU/CVU: son 22 dígitos y no coincide el verificador."),
    holder_name: z
      .string()
      .trim()
      .min(1, "Ingresá el titular.")
      .max(HOLDER_NAME_MAX, `Máximo ${HOLDER_NAME_MAX} caracteres.`),
    bank_name: z
      .string()
      .trim()
      .min(1, "Ingresá el banco.")
      .max(BANK_NAME_MAX, `Máximo ${BANK_NAME_MAX} caracteres.`),
    holder_cuit: z
      .string()
      .transform((value) => value.replace(SEPARATORS, ""))
      .refine((value) => CUIT_PATTERN.test(value), "Ingresá un CUIT de 11 dígitos.")
      .refine(
        (value) => !CUIT_PATTERN.test(value) || isValidCuit(value),
        "Revisá el CUIT: no coincide el dígito verificador.",
      ),
  })
  .strict();

export type TransferAccountInput = z.input<typeof transferAccountSchema>;
export type TransferAccountValues = z.output<typeof transferAccountSchema>;

/** Limits shared with the backend's admin schema for `storefront_settings`. */
export const PICKUP_ADDRESS_MAX = 200;
export const PICKUP_HOURS_MAX = 200;

export const storefrontSettingsSchema = z
  .object({
    pickup_address: z
      .string()
      .trim()
      .min(1, "Ingresá la dirección del local.")
      .max(PICKUP_ADDRESS_MAX, `Máximo ${PICKUP_ADDRESS_MAX} caracteres.`),
    pickup_hours: z
      .string()
      .trim()
      .min(1, "Ingresá el horario de retiro.")
      .max(PICKUP_HOURS_MAX, `Máximo ${PICKUP_HOURS_MAX} caracteres.`),
  })
  .strict();

export type StorefrontSettingsValues = z.output<typeof storefrontSettingsSchema>;
