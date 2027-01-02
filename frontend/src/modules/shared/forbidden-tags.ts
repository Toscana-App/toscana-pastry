/**
 * Texts that promise absence of gluten ("Sin TACC", "Sin gluten", "Libre de
 * gluten", "Apto celíacos"...). Toscana has no certification, so they are
 * never shown in the store and cannot be saved. Same steps and patterns as the
 * backend's `domain/tags.py`; both test against
 * `backend/tests/fixtures/forbidden_tags.json`.
 *
 * The text is compared phrase by phrase and word by word, with no accents and
 * no case: "Sin T.A.C.C." reads "sin tacc", "S/TACC" reads "sin tacc" and
 * "Apto p/ celíacos" reads "apto para celiacos". A period, comma, colon,
 * parenthesis or spaced dash ends a phrase, so "Contiene gluten. Freezer: 3
 * meses" never reads as "gluten free".
 */

/** Warnings come out first: "No apto celíacos" is what a celiac needs to read. "No" has to be its own word. */
const NEGATED_CLAIMS = new RegExp(
  "\\bno (?:es |son |esta |estan )?" +
    "(?:apt[oa]s? (?:para )?celia(?:c|qu)\\w*" +
    "|ideal(?:es)? (?:para )?celia(?:c|qu)\\w*" +
    "|libres? (?:de )?(?:gluten|tacc)\\b)",
  "g",
);
const FORBIDDEN_PATTERNS = [
  "\\bsin ?(?:tacc|gluten)\\b",
  "\\blibres? (?:de )?(?:gluten|tacc)\\b",
  "\\b(?:gluten|tacc) ?free\\b",
  "\\bapt[oa]s? (?:para )?celia(?:c|qu)",
  "\\bideal(?:es)? (?:para )?celia(?:c|qu)",
  "\\bno contiene (?:tacc|gluten)\\b",
  "\\b0 ?(?:gluten|tacc)\\b",
] as const;
const FORBIDDEN = new RegExp(FORBIDDEN_PATTERNS.join("|"));
const DOTTED = /\b((?:[a-z]\.){2,}[a-z]?)\.?/g;
const SPACED_DASH = /\s[-\u2010-\u2015\u2212]+\s/g;
const DASH = /[-\u2010-\u2015\u2212]/g;
const SIN_SLASH = /\bs\s*\/\s*/g;
const PARA_SLASH = /\bp\s*\/\s*/g;
const PHRASE_END = /[.!?;:,()[\]{}|\n•·]/;
const WORD = /[\p{L}\p{N}]+/gu;

function phrases(text: string): string[] {
  const folded = text
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(DOTTED, (_match, letters: string) => letters.replace(/\./g, ""))
    .replace(SPACED_DASH, " | ")
    .replace(DASH, " ")
    .replace(SIN_SLASH, "sin ")
    .replace(PARA_SLASH, "para ");
  return folded.split(PHRASE_END).map((part) => (part.match(WORD) ?? []).join(" "));
}

/** Used for tags, categories, flavor names, product names and descriptions. */
export function isForbiddenTag(tag: string): boolean {
  return phrases(tag).some((phrase) => FORBIDDEN.test(phrase.replace(NEGATED_CLAIMS, " ")));
}

/** Tags that can be shown: the forbidden ones left out. */
export function visibleTags(tags: readonly string[] | undefined): string[] {
  return (tags ?? []).filter((tag) => !isForbiddenTag(tag));
}
