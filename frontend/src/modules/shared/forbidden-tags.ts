/**
 * Tags that promise absence of gluten ("Sin TACC", "Sin gluten", "Libre de
 * gluten", "Apto celíacos"...). Toscana has no certification, so these tags
 * are never shown in the store and cannot be added. Same rule and list as the
 * backend's `domain/tags.py`; both test against
 * `backend/tests/fixtures/forbidden_tags.json`.
 */
const FORBIDDEN_FRAGMENTS = [
  "sintacc",
  "singluten",
  "libredetacc",
  "libredegluten",
  "taccfree",
  "glutenfree",
  "aptoceliac",
  "aptoparaceliac",
  "0tacc",
  "0gluten",
] as const;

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
  return FORBIDDEN_FRAGMENTS.some((fragment) => compact.includes(fragment));
}

/** Tags that can be shown: the forbidden ones left out. */
export function visibleTags(tags: readonly string[] | undefined): string[] {
  return (tags ?? []).filter((tag) => !isForbiddenTag(tag));
}
