"""Tags that promise absence: Toscana has no "Sin TACC" certification."""

import pytest

from domain.tags import (
    TAG_NOT_ALLOWED,
    ForbiddenTagError,
    is_forbidden_tag,
    visible_tags,
)


@pytest.mark.parametrize(
    "tag",
    [
        "Sin TACC",
        "sin tacc",
        "SIN-TACC",
        "sin_tacc",
        "Sin gluten",
        "sin-gluten",
        "  Sin   GLUTEN ",
    ],
)
def test_forbidden_spellings(tag):
    assert is_forbidden_tag(tag)


@pytest.mark.parametrize("tag", ["Sín glutén", "sin  tácc"])
def test_accents_do_not_hide_a_forbidden_tag(tag):
    assert is_forbidden_tag(tag)


@pytest.mark.parametrize("tag", ["Vegano", "Con gluten", "Sin azúcar", "Keto", "sin"])
def test_other_tags_are_allowed(tag):
    assert not is_forbidden_tag(tag)


def test_visible_tags_drops_only_the_forbidden_ones_in_order():
    assert visible_tags(["Vegano", "Sin TACC", "Keto", "sin gluten"]) == [
        "Vegano",
        "Keto",
    ]


def test_the_error_carries_the_code():
    assert str(ForbiddenTagError()) == TAG_NOT_ALLOWED == "tag_not_allowed"


def test_new_forbidden_tags_ignores_the_ones_already_saved():
    from domain.tags import new_forbidden_tags

    assert new_forbidden_tags(["Vegano", "sin tacc"], existing=["Sin TACC"]) == []
    assert new_forbidden_tags(["Vegano", "Sin gluten"], existing=["Sin TACC"]) == [
        "Sin gluten"
    ]
    assert new_forbidden_tags(["Sin TACC"]) == ["Sin TACC"]
