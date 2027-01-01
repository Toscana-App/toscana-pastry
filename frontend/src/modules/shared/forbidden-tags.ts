/**
 * "Sin TACC" and "Sin gluten" in any case, accent or hyphen form. Toscana has
 * no certification, so these tags are never shown in the store and cannot be
 * added (the backend also hides and refuses them; this keeps an older
 * response from showing one).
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
