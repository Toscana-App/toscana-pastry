/**
 * Tags that promise absence of gluten ("Sin TACC", "Sin gluten", "Libre de
 * gluten", "Apto celíacos"...). Toscana has no certification, so these tags
 * are never shown in the store and cannot be added. Same rule and patterns as
 * the backend's `domain/tags.py`; both test against
 * `backend/tests/fixtures/forbidden_tags.json`.
 */
/** Warnings come out first: "No apto celíacos" is what a celiac needs to read. */
const ALLOWED_WARNINGS = [
  "no(?:es)?apt[oa]s?(?:para|p/?)?celia(?:c|qu)",
  "no(?:es)?ideal(?:es)?(?:para|p/?)?celia(?:c|qu)",
] as const;
const FORBIDDEN_PATTERNS = [
  "sin/?tacc",
  "s/tacc",
  "sin/?gluten",
  "s/gluten",
  "libres?(?:de)?/?(?:gluten|tacc)",
  "(?:gluten|tacc)/?free",
  "apt[oa]s?(?:para|p/?)?celia(?:c|qu)",
  "ideal(?:es)?(?:para|p/?)?celia(?:c|qu)",
  "nocontiene(?:tacc|gluten)",
  "0(?:gluten|tacc)",
] as const;
const ALLOWED = new RegExp(ALLOWED_WARNINGS.join("|"), "g");
const FORBIDDEN = new RegExp(FORBIDDEN_PATTERNS.join("|"));

/** No accents, no case, only letters, digits and "/": "Sin T.A.C.C." → "sintacc", "S/TACC" → "s/tacc". */
function compactTag(tag: string): string {
  return tag
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}/]/gu, "");
}

/** Used for tags, categories, flavor names, product names and descriptions. */
export function isForbiddenTag(tag: string): boolean {
  return FORBIDDEN.test(compactTag(tag).replace(ALLOWED, ""));
}

/** Tags that can be shown: the forbidden ones left out. */
export function visibleTags(tags: readonly string[] | undefined): string[] {
  return (tags ?? []).filter((tag) => !isForbiddenTag(tag));
}
