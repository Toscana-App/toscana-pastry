"""US-RES-01 T1: closed list of allergens, URL slugs and forbidden tags."""

import pytest

from domain.allergens import (
    DEFAULT_ALLERGEN_NOTICE,
    Allergen,
    AllergenError,
    contains_line,
    is_forbidden_tag,
    parse_allergen_list,
    sorted_allergens,
    visible_tags,
)


@pytest.mark.parametrize(
    ("allergen", "label", "slug"),
    [
        (Allergen.TREE_NUTS, "Contiene frutos secos", "frutos-secos"),
        (Allergen.EGG, "Contiene huevo", "huevo"),
        (Allergen.MILK, "Contiene leche", "leche"),
        (Allergen.GLUTEN, "Contiene gluten", "gluten"),
        (Allergen.SOY, "Contiene soja", "soja"),
    ],
)
def test_each_allergen_has_its_label_and_slug(allergen, label, slug):
    assert allergen.label == label
    assert allergen.slug == slug
    assert Allergen.from_slug(slug) is allergen


def test_values_are_the_api_names():
    assert [a.value for a in Allergen] == ["tree_nuts", "egg", "milk", "gluten", "soy"]


def test_unknown_values_are_rejected():
    with pytest.raises(AllergenError):
        parse_allergen_list("tree_nuts,lactosa")
    with pytest.raises(AllergenError):
        Allergen.from_slug("xyz")


def test_the_list_parses_dedupes_and_keeps_the_canonical_order():
    assert parse_allergen_list(" egg ,tree_nuts,egg") == (
        Allergen.TREE_NUTS,
        Allergen.EGG,
    )
    assert parse_allergen_list("") == ()
    assert parse_allergen_list(None) == ()


def test_the_list_is_capped_in_length():
    with pytest.raises(AllergenError):
        parse_allergen_list("egg," * 40)


def test_sorted_allergens():
    assert sorted_allergens([Allergen.SOY, Allergen.EGG]) == (
        Allergen.EGG,
        Allergen.SOY,
    )


def test_contains_line():
    assert contains_line([Allergen.EGG, Allergen.TREE_NUTS]) == (
        "Contiene: frutos secos, huevo"
    )
    assert contains_line([]) is None


@pytest.mark.parametrize(
    "tag",
    [
        "Sin TACC",
        "sin tacc",
        "Sin gluten",
        "sin-gluten",
        "SIN GLUTEN",
        "Sín glutén",
        " sin_tacc ",
    ],
)
def test_forbidden_tags(tag):
    assert is_forbidden_tag(tag)


@pytest.mark.parametrize("tag", ["Sin azúcar", "Vegano", "gluten", "tacc"])
def test_other_tags_are_allowed(tag):
    assert not is_forbidden_tag(tag)


def test_visible_tags_leave_the_forbidden_ones_out():
    assert visible_tags(("Vegano", "Sin TACC", "sin gluten")) == ["Vegano"]


def test_default_notice():
    assert DEFAULT_ALLERGEN_NOTICE == (
        "Elaborado en un ambiente donde se manipulan frutos secos, huevo y leche. "
        "Puede contener trazas."
    )


def test_error_messages_do_not_use_the_word_alergeno():
    """Gaspar: "alérgenos" is not a word used in Argentina; the UI says "Qué contiene"."""
    messages = []
    for call in (
        lambda: parse_allergen_list("lactosa"),
        lambda: Allergen.from_slug("xyz"),
        lambda: parse_allergen_list("egg," * 40),
    ):
        with pytest.raises(AllergenError) as exc:
            call()
        messages.append(str(exc.value))
    assert messages[0] == "ingrediente desconocido en Qué contiene: 'lactosa'"
    assert messages[1] == "ingrediente desconocido en Qué contiene: 'xyz'"
    assert messages[2] == "la lista de Qué contiene es demasiado larga"
    assert not any("alérgeno" in m.lower() for m in messages)
