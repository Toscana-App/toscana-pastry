"""US-SAB-07: budget items with flavor, priced and converted with the effective recipe."""

import dataclasses
from decimal import Decimal

import pytest

from domain.budgets import Budget, BudgetItem, CalculationMode
from domain.models import (
    BusinessSettings,
    Ingredient,
    Product,
    RecipeItem,
    Variant,
)
from domain.use_cases import (
    BudgetItemDraft,
    BudgetVariantError,
    ConvertBudgetToOrder,
    DeriveBudgetItems,
)
from domain.variants import variant_error_message

CHOCO = Variant(
    id="v-choco",
    name="Chocolate",
    extras=(RecipeItem(ingredient_id="cocoa", qty=Decimal("1"), unit="unidad"),),
)
VAINILLA = Variant(id="v-vainilla", name="Vainilla", position=1)
LIMON = Variant(id="v-off", name="Limón", available=False, position=2)


def _settings() -> BusinessSettings:
    return BusinessSettings(
        hourly_rate=Decimal("150"), margin_pct=Decimal("100"), round_step=Decimal("5")
    )


def _ingredients() -> list[Ingredient]:
    return [
        Ingredient(
            name="Harina",
            unit="kg",
            price_per_unit=Decimal("2800"),
            stock_qty=Decimal("10"),
            id="flour",
        ),
        Ingredient(
            name="Cacao",
            unit="unidad",
            price_per_unit=Decimal("100"),
            stock_qty=Decimal("10"),
            id="cocoa",
        ),
    ]


def _budin(*variants: Variant) -> Product:
    return Product(
        name="Budín",
        category="Budines",
        recipe=(RecipeItem(ingredient_id="flour", qty=Decimal("250"), unit="g"),),
        prep_time_min=30,
        servings=6,
        id="budin",
        variants=variants or (CHOCO, VAINILLA, LIMON),
    )


def _torta() -> Product:
    return dataclasses.replace(_budin(), id="torta", name="Torta", variants=())


class FakeProducts:
    def __init__(self, *products):
        self._by_id = {p.id: p for p in products}

    async def get(self, product_id):
        return self._by_id.get(product_id)


class FakeIngredients:
    def __init__(self, items):
        self._items = list(items)

    async def list(self, q, category, page, page_size):
        start = (page - 1) * page_size
        return self._items[start : start + page_size], len(self._items)


class FakeSettings:
    async def get(self):
        return _settings()


class FakeOrders:
    def __init__(self):
        self.created = []

    async def create_full_from_budget(self, order, budget_id):
        self.created.append(order)
        return dataclasses.replace(order, id="order-1")


class FakeBudgets:
    def __init__(self, budget):
        self.budget = budget

    async def get(self, budget_id):
        return self.budget


def _derive(products=None):
    products = products or (_budin(), _torta())
    return DeriveBudgetItems(FakeProducts(*products), FakeIngredients(_ingredients()))


class TestDerive:
    async def test_two_flavors_of_the_same_product(self):
        items, _ = await _derive().execute(
            _settings(),
            [
                BudgetItemDraft("budin", 2, variant_id="v-choco"),
                BudgetItemDraft("budin", 1, variant_id="v-vainilla"),
            ],
            None,
            CalculationMode.COST_PLUS,
        )
        choco, vainilla = items
        assert (choco.variant_id, choco.variant_name) == ("v-choco", "Chocolate")
        assert choco.display_name == "Budín · Chocolate"
        assert choco.unit_cost == Decimal("875")
        assert choco.unit_selling == Decimal("1750")
        assert vainilla.unit_cost == Decimal("775")
        assert choco.product_name == "Budín"

    async def test_override_on_a_flavored_item_is_kept(self):
        items, _ = await _derive().execute(
            _settings(),
            [BudgetItemDraft("budin", 1, Decimal("3000"), variant_id="v-choco")],
            None,
            CalculationMode.MANUAL,
        )
        assert items[0].unit_selling == Decimal("3000")
        assert items[0].price_overridden is True

    async def test_item_without_flavor_has_no_variant(self):
        items, _ = await _derive().execute(
            _settings(), [BudgetItemDraft("torta", 1)], None, CalculationMode.COST_PLUS
        )
        assert (items[0].variant_id, items[0].variant_name) == (None, None)
        assert items[0].display_name == "Torta"

    @pytest.mark.parametrize(
        ("draft", "message"),
        [
            (BudgetItemDraft("budin", 1), "El producto Budín requiere elegir un sabor"),
            (
                BudgetItemDraft("torta", 1, variant_id="v-choco"),
                "El producto Torta no tiene sabores",
            ),
            (
                BudgetItemDraft("budin", 1, variant_id="nope"),
                "El sabor elegido no existe para Budín",
            ),
            (
                BudgetItemDraft("budin", 1, variant_id="v-off"),
                "El sabor Limón de Budín no está disponible",
            ),
        ],
    )
    async def test_flavor_errors_in_spanish(self, draft, message):
        with pytest.raises(BudgetVariantError, match=message):
            await _derive().execute(
                _settings(), [draft], None, CalculationMode.COST_PLUS
            )


def _budget(*items: BudgetItem) -> Budget:
    return Budget(
        customer_id="c1",
        customer_name="Maria",
        customer_phone="1",
        items=items,
        margin_pct=None,
        status="enviado",
        seq="#00001",
        id="b1",
    )


def _choco_item(**overrides) -> BudgetItem:
    fields = dict(
        product_id="budin",
        product_name="Budín",
        qty=2,
        unit_cost=Decimal("875"),
        unit_selling=Decimal("1750"),
        variant_id="v-choco",
        variant_name="Chocolate",
    )
    fields.update(overrides)
    return BudgetItem(**fields)


def _convert(budget: Budget, product: Product):
    orders = FakeOrders()
    use_case = ConvertBudgetToOrder(
        FakeBudgets(budget),
        orders,
        FakeProducts(product),
        FakeIngredients(_ingredients()),
        FakeSettings(),
    )
    return use_case, orders


class TestConvert:
    async def test_flavor_and_effective_recipe_reach_the_order(self):
        use_case, orders = _convert(_budget(_choco_item()), _budin())
        await use_case.execute("b1")
        order = orders.created[0]
        item = order.items[0]
        assert (item.variant_id, item.variant_name) == ("v-choco", "Chocolate")
        assert item.product_name == "Budín"
        lines = order.snapshots[item.safe_id].lines
        assert {line.ingredient_id for line in lines} == {"flour", "cocoa"}

    async def test_deleted_flavor_blocks_the_conversion(self):
        use_case, orders = _convert(_budget(_choco_item()), _budin(VAINILLA))
        with pytest.raises(
            BudgetVariantError, match="El sabor elegido no existe para Budín"
        ):
            await use_case.execute("b1")
        assert orders.created == []

    async def test_turned_off_flavor_blocks_the_conversion(self):
        off = dataclasses.replace(CHOCO, available=False)
        use_case, orders = _convert(_budget(_choco_item()), _budin(off, VAINILLA))
        with pytest.raises(
            BudgetVariantError, match="Chocolate de Budín no está disponible"
        ):
            await use_case.execute("b1")
        assert orders.created == []


def test_message_for_an_unknown_code_falls_back_to_not_found():
    assert variant_error_message("x", _budin(), "nope") == (
        "El sabor elegido no existe para Budín"
    )


class TestDocumentsShowTheFlavor:
    def _budget(self) -> Budget:
        from domain.budgets import BudgetItemInput, derive_budget_items

        items, _totals = derive_budget_items(
            (
                BudgetItemInput(
                    "budin",
                    "Budín",
                    2,
                    Decimal("13"),
                    variant_id="v-choco",
                    variant_name="Chocolate",
                ),
                ("torta", "Torta", 1, Decimal("10"), None, ()),
            ),
            Decimal("100"),
        )
        return Budget(
            customer_id="c1",
            customer_name="Ana",
            customer_phone="5493541000001",
            items=items,
            margin_pct=Decimal("100"),
            seq="#00001",
            version=1,
            status="enviado",
        )

    def test_whatsapp_message_names_the_flavor(self):
        from domain.whatsapp import budget_whatsapp_message

        msg = budget_whatsapp_message(self._budget(), "T", "http://x/pdf/tok")
        assert "2 x Budín · Chocolate — $52,00" in msg
        assert "1 x Torta — $20,00" in msg

    def test_pdf_payload_names_the_flavor(self):
        from data.pdf.client import budget_pdf_payload

        names = [
            item["product_name"]
            for item in budget_pdf_payload(self._budget(), "T", "")["items"]
        ]
        assert names == ["Budín · Chocolate", "Torta"]
