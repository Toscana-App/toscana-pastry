import { z } from "zod";
import {
  MAX_PRODUCT_VARIANTS,
  MAX_RECIPE_LINES,
  PRODUCT_DIFFICULTIES,
  RECIPE_UNITS,
  VARIANT_NAME_MAX_LENGTH,
  VARIANT_NAME_MIN_LENGTH,
} from "./types";
import { isForbiddenTag } from "@/modules/shared/forbidden-tags";
import {
  FORBIDDEN_CATEGORY_MESSAGE,
  FORBIDDEN_DESCRIPTION_MESSAGE,
  FORBIDDEN_NAME_MESSAGE,
  FORBIDDEN_TAG_MESSAGE,
  FORBIDDEN_VARIANT_NAME_MESSAGE,
} from "./forbidden-text";

/** Toscana has no "Sin TACC" certification; the backend refuses the same texts. */
const noGlutenFreeClaim = (value: string | undefined) => !value || !isForbiddenTag(value);

export const recipeItemSchema = z
  .object({
    ingredient_id: z
      .string()
      .trim()
      .min(1, "Elegí un insumo")
      .max(36, "Insumo inválido"),
    qty: z
      .number({ message: "Ingresá una cantidad" })
      .positive("Debe ser mayor que 0"),
    unit: z.enum(RECIPE_UNITS, { message: "Unidad inválida" }),
  })
  .strict();

export type RecipeItemValues = z.infer<typeof recipeItemSchema>;

export const VARIANT_DUPLICATE_MESSAGE = "Ese sabor ya está cargado";
export const VARIANT_MAX_MESSAGE = `Máximo ${MAX_PRODUCT_VARIANTS} sabores`;

export const variantNameSchema = z
  .string()
  .trim()
  .min(
    VARIANT_NAME_MIN_LENGTH,
    `El sabor necesita al menos ${VARIANT_NAME_MIN_LENGTH} caracteres`,
  )
  .max(
    VARIANT_NAME_MAX_LENGTH,
    `Máximo ${VARIANT_NAME_MAX_LENGTH} caracteres por sabor`,
  )
  .refine(noGlutenFreeClaim, FORBIDDEN_VARIANT_NAME_MESSAGE);

export const variantSchema = z
  .object({
    id: z.string().min(1).max(36).optional(),
    name: variantNameSchema,
    available: z.boolean(),
    extras: z.array(recipeItemSchema),
  })
  .strict();

export type VariantValues = z.infer<typeof variantSchema>;

export const productFormSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(2, "Mínimo 2 caracteres")
      .max(120, "Máximo 120 caracteres")
      .refine(noGlutenFreeClaim, FORBIDDEN_NAME_MESSAGE),
    category: z
      .string()
      .trim()
      .min(1, "Ingresá una categoría")
      .max(60, "Máximo 60 caracteres")
      .refine(noGlutenFreeClaim, FORBIDDEN_CATEGORY_MESSAGE),
    description: z
      .string()
      .trim()
      .max(500, "Máximo 500 caracteres")
      .refine(noGlutenFreeClaim, FORBIDDEN_DESCRIPTION_MESSAGE)
      .optional(),
    prep_time_min: z
      .number({ message: "Ingresá un tiempo válido" })
      .int("Debe ser entero")
      .min(1, "Debe ser mayor que 0")
      .max(1440, "Máximo 1440 minutos"),
    servings: z
      .number({ message: "Ingresá una cantidad válida" })
      .int("Debe ser entero")
      .min(1, "Mínimo 1 porción")
      .max(999, "Máximo 999 porciones"),
    difficulty: z.enum(PRODUCT_DIFFICULTIES, { message: "Dificultad inválida" }),
    tags: z
      .array(
        z
          .string()
          .trim()
          .min(1, "Tag vacío")
          .max(30, "Máximo 30 caracteres por tag"),
      )
      .max(10, "Máximo 10 tags")
      .refine((tags: string[]) => tags.every(noGlutenFreeClaim), FORBIDDEN_TAG_MESSAGE)
      .refine(
        (tags: string[]) =>
          new Set(tags.map((tag: string) => tag.toLowerCase())).size ===
          tags.length,
        "No repitas tags",
      ),
    recipe: z
      .array(recipeItemSchema)
      .min(1, "La receta necesita al menos un insumo"),
    available: z.boolean().optional(),
    variants: z
      .array(variantSchema)
      .max(MAX_PRODUCT_VARIANTS, VARIANT_MAX_MESSAGE)
      .optional(),
  })
  .strict()
  .superRefine((values, ctx) => {
    const variants = values.variants ?? [];
    const baseIds = new Set(values.recipe.map((item) => item.ingredient_id));
    const names = new Set<string>();
    variants.forEach((variant, variantIndex) => {
      const key = variant.name.trim().toLowerCase();
      if (names.has(key)) {
        ctx.addIssue({
          code: "custom",
          path: ["variants", variantIndex, "name"],
          message: VARIANT_DUPLICATE_MESSAGE,
        });
      }
      names.add(key);

      // PS5 (Gaspar, 2026-12-13): an extra can't repeat a base ingredient.
      const extraIds = new Set<string>();
      variant.extras.forEach((extra, extraIndex) => {
        const path = ["variants", variantIndex, "extras", extraIndex, "ingredient_id"];
        if (extra.ingredient_id && baseIds.has(extra.ingredient_id)) {
          ctx.addIssue({
            code: "custom",
            path,
            message: "Ese insumo ya está en la receta base",
          });
        } else if (extra.ingredient_id && extraIds.has(extra.ingredient_id)) {
          ctx.addIssue({
            code: "custom",
            path,
            message: "Ese insumo ya está en los extras del sabor",
          });
        }
        extraIds.add(extra.ingredient_id);
      });

      if (values.recipe.length + variant.extras.length > MAX_RECIPE_LINES) {
        ctx.addIssue({
          code: "custom",
          path: ["variants", variantIndex, "extras"],
          message: `La receta base más los extras admite como máximo ${MAX_RECIPE_LINES} insumos`,
        });
      }
    });
  });

export type ProductFormValues = z.infer<typeof productFormSchema>;

export const productDraftSchema = z
  .object({
    name: z.string(),
    category: z.string(),
    description: z.string(),
    prep_time_min: z.number(),
    servings: z.number(),
    difficulty: z.enum(PRODUCT_DIFFICULTIES),
    tags: z.array(z.string()),
    recipe: z.array(
      z.object({
        ingredient_id: z.string(),
        qty: z.number(),
        unit: z.enum(RECIPE_UNITS),
      }),
    ),
    available: z.boolean(),
    variants: z.array(
      z.object({
        id: z.string().optional(),
        name: z.string(),
        available: z.boolean(),
        extras: z.array(
          z.object({
            ingredient_id: z.string(),
            qty: z.number(),
            unit: z.enum(RECIPE_UNITS),
          }),
        ),
      }),
    ),
  })
  .partial();
