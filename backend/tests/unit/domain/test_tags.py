"""Tags that promise absence of gluten: Toscana has no "Sin TACC" certification."""

import json
from pathlib import Path

import pytest

from domain.tags import (
    TAG_NOT_ALLOWED,
    ForbiddenTagError,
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


def test_the_error_carries_the_code():
    assert str(ForbiddenTagError()) == TAG_NOT_ALLOWED == "tag_not_allowed"


def test_new_forbidden_tags_ignores_the_ones_already_saved():
    assert new_forbidden_tags(["Vegano", "sin tacc"], existing=["Sin T.A.C.C."]) == []
    assert new_forbidden_tags(["Vegano", "Sin gluten"], existing=["Sin TACC"]) == [
        "Sin gluten"
    ]
    assert new_forbidden_tags(["Sin TACC"]) == ["Sin TACC"]
