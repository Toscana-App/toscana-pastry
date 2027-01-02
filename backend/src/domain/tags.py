"""Product tags that promise absence of gluten.

Toscana has no "Sin TACC" certification, so tags like "Sin TACC", "Sin gluten",
"Libre de gluten" or "Apto celíacos" are never shown and cannot be added.
"""

import re
import unicodedata
from collections.abc import Iterable

# Shown to the admin as the 422 detail; the frontend maps each to its field
# (frontend/src/modules/products/forbidden-text.ts keeps the same texts).
FORBIDDEN_TAG_MESSAGE = (
    "No se puede usar una etiqueta como «Sin TACC» o «Sin gluten»: "
    "Toscana no tiene la certificación."
)
FORBIDDEN_CATEGORY_MESSAGE = (
    "La categoría no puede decir «Sin TACC» ni «Sin gluten»: "
    "Toscana no tiene la certificación."
)
FORBIDDEN_NAME_MESSAGE = (
    "El nombre del producto no puede decir «Sin TACC» ni «Sin gluten»: "
    "Toscana no tiene la certificación."
)
FORBIDDEN_DESCRIPTION_MESSAGE = (
    "La descripción no puede decir «Sin TACC» ni «Sin gluten»: "
    "Toscana no tiene la certificación."
)
FORBIDDEN_VARIANT_NAME_MESSAGE = (
    "El nombre del sabor no puede decir «Sin TACC» ni «Sin gluten»: "
    "Toscana no tiene la certificación."
)

# The text is compared phrase by phrase and word by word, with no accents and
# no case: "Sin T.A.C.C." reads "sin tacc", "S/TACC" reads "sin tacc" and
# "Apto p/ celíacos" reads "apto para celiacos". A period, comma, colon,
# parenthesis or spaced dash ends a phrase, so "Contiene gluten. Freezer: 3
# meses" never reads as "gluten free". frontend/src/modules/shared/
# forbidden-tags.ts keeps the same steps and patterns (same regex syntax in JS).
#
# Warnings come out first: "No apto celíacos" is what a celiac needs to read,
# not a promise. "No" has to be its own word ("Plátano apto celíacos" is a
# promise).
NEGATED_CLAIMS = (
    r"\bno (?:es |son |esta |estan )?"
    r"(?:apt[oa]s? (?:para )?celia(?:c|qu)\w*"
    r"|ideal(?:es)? (?:para )?celia(?:c|qu)\w*"
    r"|libres? (?:de )?(?:gluten|tacc)\b)"
)
# A phrase is forbidden when any of these appears in what is left.
FORBIDDEN_PATTERNS = (
    r"\bsin ?(?:tacc|gluten)\b",
    r"\blibres? (?:de )?(?:gluten|tacc)\b",
    r"\b(?:gluten|tacc) ?free\b",
    r"\bapt[oa]s? (?:para )?celia(?:c|qu)",
    r"\bideal(?:es)? (?:para )?celia(?:c|qu)",
    r"\bno contiene (?:tacc|gluten)\b",
    r"\b0 ?(?:gluten|tacc)\b",
)
_NEGATED = re.compile(NEGATED_CLAIMS)
_FORBIDDEN = re.compile("|".join(FORBIDDEN_PATTERNS))
_DOTTED = re.compile(r"\b((?:[a-z]\.){2,}[a-z]?)\.?")
_SPACED_DASH = re.compile(r"\s[-\u2010-\u2015\u2212]+\s")
_DASH = re.compile(r"[-\u2010-\u2015\u2212]")
_SIN_SLASH = re.compile(r"\bs\s*/\s*")
_PARA_SLASH = re.compile(r"\bp\s*/\s*")
_PHRASE_END = re.compile(r"[.!?;:,()\[\]{}|\n•·]")
_WORD = re.compile(r"[^\W_]+")


def _phrases(text: str) -> list[str]:
    folded = "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    ).casefold()
    folded = _DOTTED.sub(lambda match: match.group(1).replace(".", ""), folded)
    folded = _SPACED_DASH.sub(" | ", folded)
    folded = _DASH.sub(" ", folded)
    folded = _SIN_SLASH.sub("sin ", folded)
    folded = _PARA_SLASH.sub("para ", folded)
    return [" ".join(_WORD.findall(part)) for part in _PHRASE_END.split(folded)]


def is_forbidden_tag(tag: str) -> bool:
    """Used for tags, categories, flavor names, product names and descriptions."""
    return any(
        _FORBIDDEN.search(_NEGATED.sub(" ", phrase)) is not None
        for phrase in _phrases(tag)
    )


def visible_tags(tags: Iterable[str]) -> list[str]:
    """Tags that can be shown; an older budget may still hold one."""
    return [tag for tag in tags if not is_forbidden_tag(tag)]
