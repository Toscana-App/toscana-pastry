/**
 * Messages for a product text that promises absence of gluten (Toscana has no
 * "Sin TACC" certification). The form checks them before saving (schema.ts);
 * the backend's `domain/tags.py` refuses the same texts with the same words.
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
