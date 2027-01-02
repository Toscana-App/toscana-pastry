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
FORBIDDEN_VARIANT_NAME_MESSAGE = (
    "El nombre del sabor no puede decir «Sin TACC» ni «Sin gluten»: "
    "Toscana no tiene la certificación."
)

# Compared on the compact form: no accents, no case, letters and digits only,
# so "Sin T.A.C.C.", "SinTACC" and "sin tacc ✓" all read "sintacc". A tag is
# forbidden when any of these patterns appears in it. frontend/src/modules/
# shared/forbidden-tags.ts keeps the same patterns (same syntax in JS).
FORBIDDEN_PATTERNS = (
    "sintacc",
    "singluten",
    "libres?de(?:gluten|tacc)",
    "(?:gluten|tacc)free",
    "apt[oa]s?(?:para)?celiac",
    "0(?:gluten|tacc)",
)
_FORBIDDEN = re.compile("|".join(FORBIDDEN_PATTERNS))


def compact_tag(tag: str) -> str:
    folded = "".join(
        char
        for char in unicodedata.normalize("NFKD", tag)
        if not unicodedata.combining(char)
    ).casefold()
    return "".join(char for char in folded if char.isalnum())


def is_forbidden_tag(tag: str) -> bool:
    """Also used for categories and flavor names, which show next to tags."""
    compact = compact_tag(tag)
    return _FORBIDDEN.search(compact) is not None


def visible_tags(tags: Iterable[str]) -> list[str]:
    """Tags that can be shown; an older product or budget may still hold one."""
    return [tag for tag in tags if not is_forbidden_tag(tag)]


def new_forbidden_tags(tags: Iterable[str], existing: Iterable[str] = ()) -> list[str]:
    """Forbidden tags in `tags` that the product did not already have.

    A tag saved before this rule stays, hidden by `visible_tags`, so the
    product can still be edited without first cleaning it up.
    """
    kept = {compact_tag(tag) for tag in existing}
    return [
        tag for tag in tags if is_forbidden_tag(tag) and compact_tag(tag) not in kept
    ]


def is_new_forbidden_text(text: str | None, existing: str | None = None) -> bool:
    """A category or flavor name that promises absence and was not there yet."""
    if text is None or not is_forbidden_tag(text):
        return False
    return existing is None or compact_tag(existing) != compact_tag(text)
