/**
 * Tags that promise absence of gluten ("Sin TACC", "Sin gluten", "Libre de
 * gluten", "Apto celíacos"...). Toscana has no certification, so these tags
 * are never shown in the store and cannot be added. Same rule and patterns as
 * the backend's `domain/tags.py`; both test against
 * `backend/tests/fixtures/forbidden_tags.json`.
 */
const FORBIDDEN_PATTERNS = [
  "sintacc",
  "singluten",
  "libres?de(?:gluten|tacc)",
  "(?:gluten|tacc)free",
  "apt[oa]s?(?:para)?celiac",
  "0(?:gluten|tacc)",
] as const;
const FORBIDDEN = new RegExp(FORBIDDEN_PATTERNS.join("|"));

/** No accents, no case, letters and digits only: "Sin T.A.C.C." → "sintacc". */
function compactTag(tag: string): string {
  return tag
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]/gu, "");
}

export function isForbiddenTag(tag: string): boolean {
  const compact = compactTag(tag);
  return FORBIDDEN.test(compact);
}

/** Tags that can be shown: the forbidden ones left out. */
export function visibleTags(tags: readonly string[] | undefined): string[] {
  return (tags ?? []).filter((tag) => !isForbiddenTag(tag));
}
