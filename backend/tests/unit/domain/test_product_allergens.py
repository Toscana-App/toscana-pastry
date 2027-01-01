"""US-RES-01: allergens and the tag ban when a product is assembled."""

from decimal import Decimal

import pytest

from domain.allergens import Allergen
from domain.models import BusinessSettings, Ingredient, Product, RecipeItem
from domain.use_cases.product_assembly import ProductValidationError, assemble_product

FLOUR = Ingredient(
    name="Harina de almendras", unit="kg", price_per_unit=Decimal("1000")
)
SETTINGS = BusinessSettings(
    hourly_rate=Decimal("1000"), margin_pct=Decimal("30"), round_step=Decimal("10")
)


def _assemble(existing=None, **overrides):
    values = {
        "name": None if existing else "Torta",
        "category": None if existing else "Tortas",
        "description": None,
        "prep_time_min": None,
        "servings": None,
        "difficulty": None,
        "recipe": None
        if existing
        else [RecipeItem(ingredient_id=FLOUR.id, qty=Decimal("1"), unit="kg")],
        "existing": existing,
        "settings": SETTINGS,
        "ingredients_by_id": {FLOUR.id: FLOUR},
    }
    values.update(overrides)
    return assemble_product(**values)


def test_a_new_product_starts_unreviewed_without_allergens():
    product = _assemble()
    assert product.allergens == ()
    assert product.allergens_reviewed is False


def test_saving_the_allergens_marks_the_product_reviewed():
    product = _assemble(
        existing=_assemble(), allergens=[Allergen.EGG, Allergen.TREE_NUTS]
    )
    assert product.allergens == (Allergen.TREE_NUTS, Allergen.EGG)
    assert product.allergens_reviewed is True


def test_saving_an_empty_list_is_a_review_too():
    product = _assemble(existing=_assemble(), allergens=[])
    assert (product.allergens, product.allergens_reviewed) == ((), True)


def test_other_edits_keep_the_allergens_and_the_review():
    reviewed = _assemble(existing=_assemble(), allergens=[Allergen.MILK])
    edited = _assemble(existing=reviewed, name="Torta nueva")
    assert (edited.allergens, edited.allergens_reviewed) == ((Allergen.MILK,), True)


@pytest.mark.parametrize("tag", ["Sin TACC", "sin-gluten"])
def test_forbidden_tags_are_rejected(tag):
    with pytest.raises(ProductValidationError, match="^tag_not_allowed$"):
        _assemble(tags=["Vegano", tag])
    with pytest.raises(ProductValidationError, match="^tag_not_allowed$"):
        _assemble(existing=_assemble(), tags=[tag])


def test_an_old_product_with_a_forbidden_tag_can_still_be_edited():
    """Only new tags are checked: a row the migration missed keeps working."""
    old = Product(
        name="Torta",
        category="Tortas",
        recipe=(RecipeItem(ingredient_id=FLOUR.id, qty=Decimal("1"), unit="kg"),),
        tags=("Sin TACC",),
    )
    assert _assemble(existing=old, name="Torta 2").tags == ("Sin TACC",)


def test_an_unknown_allergen_is_rejected():
    with pytest.raises(ValueError):
        Product(
            name="Torta",
            category="Tortas",
            recipe=(RecipeItem(ingredient_id=FLOUR.id, qty=Decimal("1"), unit="kg"),),
            allergens=("lactosa",),
        )
