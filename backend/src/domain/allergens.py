"""Allergens of a product (US-RES-01), apart from the free tags.

The store only hides products that *contain* an allergen: it never claims
absence. Toscana has no "Sin TACC" certification (D-M1), so "Sin TACC" and
"Sin gluten" are not allowed as tags (decision 8).
"""

import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

DEFAULT_ALLERGEN_NOTICE = (
    "Elaborado en un ambiente donde se manipulan frutos secos, huevo y leche. "
    "Puede contener trazas."
)
MAX_ALLERGEN_NOTICE_LENGTH = 500
# Longest query value: the five names with commas is 31; leave some room.
MAX_ALLERGEN_PARAM_LENGTH = 100
TAG_NOT_ALLOWED = "tag_not_allowed"

_FORBIDDEN_TAGS = frozenset({"sin tacc", "sin gluten"})
# User-facing copy says "Qué contiene", never "alérgeno" (not used in Argentina).
_UNKNOWN = "ingrediente desconocido en Qué contiene"


class AllergenError(ValueError):
    """Unknown allergen, or a list too long."""


class ForbiddenTagError(ValueError):
    """A tag that promises absence ("Sin TACC", "Sin gluten")."""

    def __init__(self) -> None:
        super().__init__(TAG_NOT_ALLOWED)


class Allergen(StrEnum):
    TREE_NUTS = "tree_nuts"
    EGG = "egg"
    MILK = "milk"
    GLUTEN = "gluten"
    SOY = "soy"

    @property
    def noun(self) -> str:
        return _NOUNS[self]

    @property
    def label(self) -> str:
        return f"Contiene {self.noun}"

    @property
    def slug(self) -> str:
        """Store URL value: `/?ocultar=frutos-secos`."""
        return self.noun.replace(" ", "-")

    @classmethod
    def from_slug(cls, slug: str) -> "Allergen":
        for allergen in cls:
            if allergen.slug == slug:
                return allergen
        raise AllergenError(f"{_UNKNOWN}: {slug!r}")


_NOUNS = {
    Allergen.TREE_NUTS: "frutos secos",
    Allergen.EGG: "huevo",
    Allergen.MILK: "leche",
    Allergen.GLUTEN: "gluten",
    Allergen.SOY: "soja",
}
_ORDER = {allergen: index for index, allergen in enumerate(Allergen)}


def sorted_allergens(allergens: Iterable[Allergen | str]) -> tuple[Allergen, ...]:
    """Without repeats, in the order of the list (frutos secos first)."""
    unique = {Allergen(value) for value in allergens}
    return tuple(sorted(unique, key=_ORDER.__getitem__))


def parse_allergen(value: str) -> Allergen:
    try:
        return Allergen(value.strip())
    except ValueError as exc:
        raise AllergenError(f"{_UNKNOWN}: {value.strip()!r}") from exc


def parse_allergen_list(raw: str | None) -> tuple[Allergen, ...]:
    """`tree_nuts,egg` of the API query; unknown values raise AllergenError."""
    if not raw or not raw.strip():
        return ()
    if len(raw) > MAX_ALLERGEN_PARAM_LENGTH:
        raise AllergenError("la lista de Qué contiene es demasiado larga")
    return sorted_allergens(
        parse_allergen(part) for part in raw.split(",") if part.strip()
    )


def contains_line(allergens: Iterable[Allergen | str]) -> str | None:
    """ "Contiene: frutos secos, huevo", or None without allergens."""
    ordered = sorted_allergens(allergens)
    if not ordered:
        return None
    return "Contiene: " + ", ".join(allergen.noun for allergen in ordered)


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
    """Tags that can be shown; old copies may still hold a forbidden one."""
    return [tag for tag in tags if not is_forbidden_tag(tag)]


@dataclass(frozen=True)
class BudgetAllergens:
    """Current allergens of a budget's products and the trace notice (S10).

    Read when the PDF or the WhatsApp message is made, not copied into the
    item: the budget shows what the product contains today.
    """

    by_product: Mapping[str, tuple[Allergen, ...]] = field(default_factory=dict)
    notice: str | None = None

    def line_for(self, product_id: str) -> str | None:
        return contains_line(self.by_product.get(product_id, ()))

    def fingerprint(self) -> dict:
        """What changes the rendered document, for the PDF cache key."""
        return {
            "by_product": {
                product_id: [allergen.value for allergen in allergens]
                for product_id, allergens in sorted(self.by_product.items())
            },
            "notice": self.notice,
        }
