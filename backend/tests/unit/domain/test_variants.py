from decimal import Decimal

import pytest

from domain.models import (
    MAX_PRODUCT_VARIANTS,
    MAX_RECIPE_LINES,
    Product,
    RecipeItem,
    Variant,
)
from domain.variants import (
    VariantError,
    resolve_variant,
    with_variant,
)


def _item(ingredient_id: str, qty: str = "100", unit: str = "g") -> RecipeItem:
    return RecipeItem(ingredient_id=ingredient_id, qty=Decimal(qty), unit=unit)


def _product(**overrides) -> Product:
    values = {
        "name": "Budín mediano",
        "category": "Budines",
        "recipe": (_item("flour"), _item("sugar")),
    }
    values.update(overrides)
    return Product(**values)


def _variant(name: str = "Chocolate", **overrides) -> Variant:
    values = {"name": name, "extras": (_item("cocoa", "20"),)}
    values.update(overrides)
    return Variant(**values)


class TestVariant:
    def test_variant_without_extras_is_valid(self):
        variant = Variant(name="Vainilla")

        assert variant.extras == ()
        assert variant.available is True

    @pytest.mark.parametrize("name", ["", " ", "A", "  B  ", "x" * 41])
    def test_name_must_have_2_to_40_characters(self, name):
        with pytest.raises(ValueError, match="sabor"):
            Variant(name=name)

    def test_name_of_40_characters_is_valid(self):
        assert Variant(name="x" * 40).name == "x" * 40

    def test_name_with_surrounding_spaces_is_rejected(self):
        with pytest.raises(ValueError, match="espacios"):
            Variant(name=" Chocolate ")

    def test_duplicated_extra_ingredient_is_rejected(self):
        with pytest.raises(ValueError, match="duplicado"):
            Variant(name="Chocolate", extras=(_item("cocoa"), _item("cocoa")))


class TestProductVariants:
    def test_product_without_variants_is_valid(self):
        product = _product()

        assert product.variants == ()

    def test_accepts_up_to_the_variant_limit(self):
        variants = tuple(
            Variant(name=f"Sabor {index}") for index in range(MAX_PRODUCT_VARIANTS)
        )

        assert len(_product(variants=variants).variants) == 10

    def test_rejects_more_variants_than_the_limit(self):
        variants = tuple(Variant(name=f"Sabor {index}") for index in range(11))

        with pytest.raises(ValueError, match="10 sabores"):
            _product(variants=variants)

    def test_rejects_names_repeated_ignoring_case(self):
        with pytest.raises(ValueError, match="repetido"):
            _product(variants=(Variant(name="chocolate"), Variant(name="Chocolate")))

    def test_rejects_extra_that_repeats_a_base_ingredient(self):
        with pytest.raises(ValueError, match="receta base"):
            _product(variants=(_variant(extras=(_item("sugar", "50"),)),))

    def test_rejects_base_plus_extras_over_the_recipe_limit(self):
        base = tuple(_item(f"base-{index}") for index in range(MAX_RECIPE_LINES - 1))
        extras = (_item("extra-1"), _item("extra-2"))

        with pytest.raises(ValueError, match="30"):
            _product(recipe=base, variants=(_variant(extras=extras),))

    def test_base_plus_extras_at_the_limit_is_valid(self):
        base = tuple(_item(f"base-{index}") for index in range(MAX_RECIPE_LINES - 1))

        product = _product(recipe=base, variants=(_variant(extras=(_item("x"),)),))

        assert len(product.variants) == 1

    def test_ingredient_ids_include_base_and_every_variant_extra(self):
        product = _product(
            variants=(
                _variant("Chocolate", extras=(_item("cocoa"),)),
                _variant("Limón", extras=(_item("lemon"), _item("zest"))),
            )
        )

        assert product.ingredient_ids() == {"flour", "sugar", "cocoa", "lemon", "zest"}

    def test_ingredient_ids_without_variants_are_the_base(self):
        assert _product().ingredient_ids() == {"flour", "sugar"}


class TestWithVariant:
    def test_effective_recipe_is_base_followed_by_extras(self):
        chocolate = _variant(extras=(_item("cocoa", "20"),))
        product = _product(variants=(chocolate,))

        effective = with_variant(product, chocolate)

        assert [item.ingredient_id for item in effective.recipe] == [
            "flour",
            "sugar",
            "cocoa",
        ]
        assert effective.variants == ()
        assert effective.id == product.id
        assert effective.name == product.name

    def test_variant_without_extras_keeps_the_base_recipe(self):
        vanilla = Variant(name="Vainilla")
        product = _product(variants=(vanilla,))

        assert with_variant(product, vanilla).recipe == product.recipe

    def test_no_variant_returns_the_product_unchanged(self):
        product = _product()

        assert with_variant(product, None) is product


class TestResolveVariant:
    def test_product_without_variants_and_no_id_resolves_to_none(self):
        assert resolve_variant(_product(), None) is None

    def test_returns_the_requested_variant(self):
        chocolate = _variant()
        product = _product(variants=(chocolate, Variant(name="Vainilla")))

        assert resolve_variant(product, chocolate.id) is chocolate

    def test_product_with_variants_requires_one(self):
        product = _product(variants=(_variant(),))

        with pytest.raises(VariantError) as error:
            resolve_variant(product, None)

        assert error.value.code == "variant_required"

    def test_product_without_variants_does_not_allow_one(self):
        with pytest.raises(VariantError) as error:
            resolve_variant(_product(), "any-id")

        assert error.value.code == "variant_not_allowed"

    def test_unknown_variant_is_not_found(self):
        product = _product(variants=(_variant(),))

        with pytest.raises(VariantError) as error:
            resolve_variant(product, "other-id")

        assert error.value.code == "variant_not_found"

    def test_unavailable_variant_is_rejected(self):
        chocolate = _variant(available=False)
        product = _product(variants=(chocolate,))

        with pytest.raises(VariantError) as error:
            resolve_variant(product, chocolate.id)

        assert error.value.code == "variant_not_available"
        assert "Chocolate" in error.value.message
