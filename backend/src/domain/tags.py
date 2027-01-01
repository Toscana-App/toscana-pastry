"""Product tags that promise absence.

Toscana has no "Sin TACC" certification, so "Sin TACC" and "Sin gluten" are
never shown as a product tag and cannot be added as a new one.
"""

import unicodedata
from collections.abc import Iterable

TAG_NOT_ALLOWED = "tag_not_allowed"

_FORBIDDEN_TAGS = frozenset({"sin tacc", "sin gluten"})


class ForbiddenTagError(ValueError):
    """A tag that promises absence ("Sin TACC", "Sin gluten")."""

    def __init__(self) -> None:
        super().__init__(TAG_NOT_ALLOWED)


def _normalize_tag(tag: str) -> str:
    folded = "".join(
        char
        for char in unicodedata.normalize("NFD", tag)
        if not unicodedata.combining(char)
    ).lower()
    for separator in "-_":
        folded = folded.replace(separator, " ")
    return " ".join(folded.split())


def is_forbidden_tag(tag: str) -> bool:
    return _normalize_tag(tag) in _FORBIDDEN_TAGS


def visible_tags(tags: Iterable[str]) -> list[str]:
    """Tags that can be shown; an older product or budget may still hold one."""
    return [tag for tag in tags if not is_forbidden_tag(tag)]


def new_forbidden_tags(tags: Iterable[str], existing: Iterable[str] = ()) -> list[str]:
    """Forbidden tags in `tags` that the product did not already have.

    A tag saved before this rule stays, hidden by `visible_tags`, so the
    product can still be edited without first cleaning it up.
    """
    kept = {_normalize_tag(tag) for tag in existing}
    return [
        tag for tag in tags if is_forbidden_tag(tag) and _normalize_tag(tag) not in kept
    ]
