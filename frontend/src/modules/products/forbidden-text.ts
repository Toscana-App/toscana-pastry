import { ApiError } from "@/lib/api";

/**
 * Texts of the 422 the backend sends when a product would promise absence of
 * gluten (Toscana has no "Sin TACC" certification). Same texts as the
 * backend's `domain/tags.py`; the form shows each on its own field.
 */
export const FORBIDDEN_TAG_MESSAGE =
  "No se puede usar una etiqueta como «Sin TACC» o «Sin gluten»: Toscana no tiene la certificación.";
export const FORBIDDEN_CATEGORY_MESSAGE =
  "La categoría no puede decir «Sin TACC» ni «Sin gluten»: Toscana no tiene la certificación.";
export const FORBIDDEN_NAME_MESSAGE =
  "El nombre del producto no puede decir «Sin TACC» ni «Sin gluten»: Toscana no tiene la certificación.";
export const FORBIDDEN_DESCRIPTION_MESSAGE =
  "La descripción no puede decir «Sin TACC» ni «Sin gluten»: Toscana no tiene la certificación.";
export const FORBIDDEN_VARIANT_NAME_MESSAGE =
  "El nombre del sabor no puede decir «Sin TACC» ni «Sin gluten»: Toscana no tiene la certificación.";

export type ForbiddenClaimField = "name" | "description" | "tags" | "category" | "variants";

const FIELD_BY_MESSAGE: Record<string, ForbiddenClaimField> = {
  [FORBIDDEN_NAME_MESSAGE]: "name",
  [FORBIDDEN_DESCRIPTION_MESSAGE]: "description",
  [FORBIDDEN_TAG_MESSAGE]: "tags",
  [FORBIDDEN_CATEGORY_MESSAGE]: "category",
  [FORBIDDEN_VARIANT_NAME_MESSAGE]: "variants",
};

/** The form field a 422 about "Sin TACC" belongs to, or `null` for any other error. */
export function forbiddenClaimField(e: unknown): ForbiddenClaimField | null {
  if (!(e instanceof ApiError) || e.status !== 422) return null;
  const detail = (e.payload as { detail?: unknown } | null)?.detail;
  const message = typeof detail === "string" ? detail : e.message;
  return FIELD_BY_MESSAGE[message] ?? null;
}
