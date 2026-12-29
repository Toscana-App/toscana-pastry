"""US-SAB-01: the product repository stores variants and their extras."""

from dataclasses import replace
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select

from data.models import ProductVariantORM
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from domain.models import (
    Ingredient,
    IngredientInUseError,
    Product,
    RecipeItem,
    Variant,
)
from domain.use_cases.product_assembly import ProductValidationError


def _item(ingredient_id: str, qty: str = "100") -> RecipeItem:
    return RecipeItem(ingredient_id=ingredient_id, qty=Decimal(qty), unit="g")


def _budin(*variants: Variant, product_id: str = "budin") -> Product:
    return Product(
        name="Budín mediano",
        category="Budines",
        recipe=(_item("flour"),),
        variants=tuple(
            replace(variant, position=index) for index, variant in enumerate(variants)
        ),
        id=product_id,
    )


@pytest_asyncio.fixture
async def ingredients(db_session):
    repo = SQLIngredientRepository(db_session)
    for ingredient_id, name in (
        ("flour", "Harina"),
        ("cocoa", "Cacao"),
        ("lemon", "Limón"),
        ("nuts", "Nueces"),
    ):
        await repo.create(
            Ingredient(
                name=name, unit="kg", price_per_unit=Decimal(1000), id=ingredient_id
            )
        )


@pytest.fixture
def repo(db_session):
    return SQLProductRepository(db_session)


async def _stored_variants(db_session, product_id: str = "budin") -> list:
    db_session.expire_all()
    return list(
        (
            await db_session.execute(
                select(ProductVariantORM)
                .where(ProductVariantORM.product_id == product_id)
                .order_by(ProductVariantORM.name)
            )
        ).scalars()
    )


async def test_product_without_variants_reads_back_without_variants(repo, ingredients):
    await repo.create(_budin())

    product = await repo.get("budin")

    assert product.variants == ()


async def test_created_variants_read_back_in_order_with_their_extras(repo, ingredients):
    chocolate = Variant(name="Chocolate", extras=(_item("cocoa", "20"),), id="v-choc")
    lemon = Variant(name="Limón", available=False, id="v-lemon")
    await repo.create(_budin(chocolate, lemon))

    product = await repo.get("budin")

    assert [v.name for v in product.variants] == ["Chocolate", "Limón"]
    assert product.variants[0].extras[0].ingredient_id == "cocoa"
    assert product.variants[0].extras[0].qty == Decimal(20)
    assert product.variants[1].available is False
    assert product.variants[1].extras == ()


async def test_update_adds_renames_and_soft_deletes_variants(
    repo, db_session, ingredients
):
    chocolate = Variant(name="Chocolate", extras=(_item("cocoa"),), id="v-choc")
    lemon = Variant(name="Limón", id="v-lemon")
    await repo.create(_budin(chocolate, lemon))

    await repo.update(
        _budin(
            replace(chocolate, name="Chocolate amargo", extras=(_item("cocoa", "40"),)),
            Variant(name="Nuez", extras=(_item("nuts"),), id="v-nuts"),
        )
    )

    product = await repo.get("budin")
    assert [v.name for v in product.variants] == ["Chocolate amargo", "Nuez"]
    assert product.variants[0].id == "v-choc"
    assert product.variants[0].extras[0].qty == Decimal(40)
    stored = {orm.id: orm for orm in await _stored_variants(db_session)}
    assert set(stored) == {"v-choc", "v-lemon", "v-nuts"}
    assert stored["v-lemon"].deleted_at is not None
    assert stored["v-choc"].deleted_at is None


async def test_names_can_be_swapped_in_one_save(repo, ingredients):
    chocolate = Variant(name="Chocolate", id="v-choc")
    lemon = Variant(name="Limón", id="v-lemon")
    await repo.create(_budin(chocolate, lemon))

    await repo.update(
        _budin(replace(chocolate, name="Limón"), replace(lemon, name="Chocolate"))
    )

    product = await repo.get("budin")
    assert {v.id: v.name for v in product.variants} == {
        "v-choc": "Limón",
        "v-lemon": "Chocolate",
    }


async def test_removed_name_can_be_used_again(repo, ingredients):
    await repo.create(_budin(Variant(name="Chocolate", id="v-old")))
    await repo.update(_budin())

    await repo.update(_budin(Variant(name="chocolate", id="v-new")))

    product = await repo.get("budin")
    assert [(v.id, v.name) for v in product.variants] == [("v-new", "chocolate")]


async def test_update_without_variant_changes_keeps_them(repo, ingredients):
    chocolate = Variant(name="Chocolate", extras=(_item("cocoa"),), id="v-choc")
    await repo.create(_budin(chocolate))
    stored = await repo.get("budin")

    await repo.update(replace(stored, name="Budín grande"))

    product = await repo.get("budin")
    assert product.name == "Budín grande"
    assert product.variants == stored.variants


async def test_variant_extra_with_deleted_ingredient_is_rejected(repo, ingredients):
    await SQLIngredientRepository(repo.session).soft_delete("nuts")

    with pytest.raises(ProductValidationError, match="nuts"):
        await repo.create(
            _budin(Variant(name="Nuez", extras=(_item("nuts"),), id="v-nuts"))
        )


async def test_ingredient_used_only_by_a_live_variant_cannot_be_deleted(
    repo, db_session, ingredients
):
    await repo.create(
        _budin(Variant(name="Chocolate", extras=(_item("cocoa"),), id="v-choc"))
    )

    with pytest.raises(IngredientInUseError):
        await SQLIngredientRepository(db_session).soft_delete("cocoa")


async def test_ingredient_of_a_removed_variant_can_be_deleted(
    repo, db_session, ingredients
):
    await repo.create(
        _budin(Variant(name="Chocolate", extras=(_item("cocoa"),), id="v-choc"))
    )
    await repo.update(_budin())

    deleted = await SQLIngredientRepository(db_session).soft_delete("cocoa")

    assert deleted is not None


async def test_variant_names_lists_live_names_once(repo, ingredients):
    await repo.create(
        _budin(Variant(name="Chocolate", id="v1"), Variant(name="Limón", id="v2"))
    )
    await repo.create(
        Product(
            name="Torta",
            category="Tortas",
            recipe=(_item("flour"),),
            variants=(
                Variant(name="chocolate", id="v3"),
                Variant(name="Nuez", id="v4"),
            ),
            id="torta",
        )
    )
    await repo.create(_budin(Variant(name="Frutilla", id="v5"), product_id="borrado"))
    await repo.soft_delete("borrado")
    await repo.update(_budin(Variant(name="Chocolate", id="v1")))

    names = await repo.variant_names()

    assert [name.lower() for name in names] == ["chocolate", "nuez"]
