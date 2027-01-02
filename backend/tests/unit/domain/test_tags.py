"""Tags that promise absence of gluten: Toscana has no "Sin TACC" certification."""

import json
from pathlib import Path

import pytest

from domain.tags import (
    FORBIDDEN_CATEGORY_MESSAGE,
    FORBIDDEN_DESCRIPTION_MESSAGE,
    FORBIDDEN_NAME_MESSAGE,
    FORBIDDEN_TAG_MESSAGE,
    FORBIDDEN_VARIANT_NAME_MESSAGE,
    is_forbidden_tag,
    new_forbidden_tags,
    visible_tags,
)

# Shared with frontend/src/modules/shared/forbidden-tags.test.ts.
CASES = json.loads(
    (
        Path(__file__).resolve().parents[2] / "fixtures" / "forbidden_tags.json"
    ).read_text(encoding="utf-8")
)


@pytest.mark.parametrize("tag", CASES["forbidden"])
def test_forbidden_spellings(tag):
    assert is_forbidden_tag(tag)


@pytest.mark.parametrize("tag", CASES["allowed"])
def test_other_tags_are_allowed(tag):
    assert not is_forbidden_tag(tag)


def test_visible_tags_drops_only_the_forbidden_ones_in_order():
    assert visible_tags(["Vegano", "Sin TACC.", "Keto", "gluten free"]) == [
        "Vegano",
        "Keto",
    ]


def test_the_messages_are_spanish_text_the_admin_can_read():
    # frontend/src/modules/products/forbidden-text.ts shows these same texts.
    assert FORBIDDEN_TAG_MESSAGE == (
        "No se puede usar una etiqueta como «Sin TACC» o «Sin gluten»: "
        "Toscana no tiene la certificación."
    )
    assert FORBIDDEN_CATEGORY_MESSAGE == (
        "La categoría no puede decir «Sin TACC» ni «Sin gluten»: "
        "Toscana no tiene la certificación."
    )
    assert FORBIDDEN_NAME_MESSAGE == (
        "El nombre del producto no puede decir «Sin TACC» ni «Sin gluten»: "
        "Toscana no tiene la certificación."
    )
    assert FORBIDDEN_DESCRIPTION_MESSAGE == (
        "La descripción no puede decir «Sin TACC» ni «Sin gluten»: "
        "Toscana no tiene la certificación."
    )
    assert FORBIDDEN_VARIANT_NAME_MESSAGE == (
        "El nombre del sabor no puede decir «Sin TACC» ni «Sin gluten»: "
        "Toscana no tiene la certificación."
    )


def test_new_forbidden_tags_ignores_the_ones_already_saved():
    assert new_forbidden_tags(["Vegano", "sin tacc"], existing=["Sin T.A.C.C."]) == []
    assert new_forbidden_tags(["Vegano", "Sin gluten"], existing=["Sin TACC"]) == [
        "Sin gluten"
    ]
    assert new_forbidden_tags(["Sin TACC"]) == ["Sin TACC"]
