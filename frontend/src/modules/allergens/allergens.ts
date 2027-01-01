/**
 * The five allergens of US-RES-01, as the backend's `domain/allergens.py`
 * names them. The store filter only hides products that contain one: it
 * never promises absence (Toscana has no "Sin TACC" certification).
 */
export const ALLERGENS = [
  { value: "tree_nuts", slug: "frutos-secos", label: "Frutos secos", noun: "frutos secos" },
  { value: "egg", slug: "huevo", label: "Huevo", noun: "huevo" },
  { value: "milk", slug: "leche", label: "Leche", noun: "leche" },
  { value: "gluten", slug: "gluten", label: "Gluten", noun: "gluten" },
  { value: "soy", slug: "soja", label: "Soja", noun: "soja" },
] as const;

export type Allergen = (typeof ALLERGENS)[number]["value"];

/** Query key of the store URL: `/?ocultar=frutos-secos,huevo`. */
export const HIDE_PARAM = "ocultar";
/** Longest `ocultar` value the five slugs can make, with commas. */
export const HIDE_PARAM_MAX = ALLERGENS.map((a) => a.slug).join(",").length;

/** Default trace notice, used until the backend sends the admin's text. */
export const DEFAULT_ALLERGEN_NOTICE =
  "Elaborado en un ambiente donde se manipulan frutos secos, huevo y leche. Puede contener trazas.";

const BY_SLUG = new Map<string, Allergen>(ALLERGENS.map((a) => [a.slug, a.value]));
const BY_VALUE = new Map<string, (typeof ALLERGENS)[number]>(ALLERGENS.map((a) => [a.value, a]));

export function isAllergen(value: unknown): value is Allergen {
  return typeof value === "string" && BY_VALUE.has(value);
}

/** Allergens of the `ocultar` param in list order; unknown slugs are ignored. */
export function parseHideParam(raw: string | null | undefined): Allergen[] {
  if (!raw) return [];
  const picked = new Set<Allergen>();
  for (const slug of raw.split(",")) {
    const value = BY_SLUG.get(slug.trim().toLowerCase());
    if (value) picked.add(value);
  }
  return ALLERGENS.map((a) => a.value).filter((value) => picked.has(value));
}

/** `ocultar` value for the URL, in list order; empty when nothing is hidden. */
export function toHideParam(allergens: readonly Allergen[]): string {
  return ALLERGENS.filter((a) => allergens.includes(a.value))
    .map((a) => a.slug)
    .join(",");
}

/** "Contiene: frutos secos, huevo", or `null` without known allergens. */
export function containsLine(allergens: readonly unknown[] | undefined): string | null {
  const nouns = ALLERGENS.filter((a) => (allergens ?? []).includes(a.value)).map((a) => a.noun);
  if (nouns.length === 0) return null;
  return `Contiene: ${nouns.join(", ")}`;
}

/**
 * "Sin TACC" and "Sin gluten" in any case, accent or hyphen form. Toscana has
 * no certification, so these tags are never shown (the backend also drops
 * and rejects them; this keeps an old response from showing one).
 */
export function isForbiddenTag(tag: string): boolean {
  const normalized = tag
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[\s_-]+/g, " ")
    .trim();
  return normalized === "sin tacc" || normalized === "sin gluten";
}

/** Tags that can be shown: the forbidden ones left out. */
export function visibleTags(tags: readonly string[] | undefined): string[] {
  return (tags ?? []).filter((tag) => !isForbiddenTag(tag));
}
