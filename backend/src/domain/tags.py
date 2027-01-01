"""Product tags that promise absence of gluten.

Toscana has no "Sin TACC" certification, so tags like "Sin TACC", "Sin gluten",
"Libre de gluten" or "Apto celíacos" are never shown and cannot be added.
"""

import unicodedata
from collections.abc import Iterable

TAG_NOT_ALLOWED = "tag_not_allowed"

# Compared on the compact form: no accents, no case, letters and digits only,
# so "Sin T.A.C.C.", "SinTACC" and "sin tacc ✓" all read "sintacc". A tag is
# forbidden when it contains any of these. frontend/src/modules/shared/
# forbidden-tags.ts keeps the same list.
FORBIDDEN_FRAGMENTS = (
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
)


class ForbiddenTagError(ValueError):
    """A tag that promises absence of gluten ("Sin TACC", "Sin gluten")."""

    def __init__(self) -> None:
        super().__init__(TAG_NOT_ALLOWED)


def compact_tag(tag: str) -> str:
    folded = "".join(
        char
        for char in unicodedata.normalize("NFKD", tag)
        if not unicodedata.combining(char)
    ).casefold()
    return "".join(char for char in folded if char.isalnum())


def is_forbidden_tag(tag: str) -> bool:
    compact = compact_tag(tag)
    return any(fragment in compact for fragment in FORBIDDEN_FRAGMENTS)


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
