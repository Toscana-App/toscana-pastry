"""US-SAB-02: flavors as the store shows them (price per audience, stock for 1 unit)."""

from decimal import Decimal

from domain.models import BusinessSettings, Ingredient, Product, RecipeItem, Variant
from domain.store_variants import cheapest, price_store_variants

SETTINGS = BusinessSettings(
    hourly_rate=Decimal("0.01"),
    margin_pct=Decimal(0),
    round_step=Decimal(1),
    include_labor=False,
    consumer_markup_pct=Decimal(50),
)


def _ingredient(ingredient_id: str, price: str, stock: str = "100") -> Ingredient:
    return Ingredient(
        name=ingredient_id,
        unit="unidad",
        price_per_unit=Decimal(price),
        stock_qty=Decimal(stock),
        id=ingredient_id,
    )


def _item(ingredient_id: str) -> RecipeItem:
    return RecipeItem(ingredient_id=ingredient_id, qty=Decimal(1), unit="unidad")


def _product(*variants: Variant) -> Product:
    return Product(
        name="Budín",
        category="Budines",
        recipe=(_item("flour"),),
        variants=variants,
        servings=1,
        id="budin",
    )


CHOCO = Variant(name="Chocolate", extras=(_item("cocoa"),), position=0, id="v-choco")
VAINILLA = Variant(name="Vainilla", position=1, id="v-vainilla")
LIMON_OFF = Variant(
    name="Limón", extras=(_item("lemon"),), available=False, position=2, id="v-limon"
)


def _ingredients(**overrides) -> dict:
    values = {
        "flour": _ingredient("flour", "1000"),
        "cocoa": _ingredient("cocoa", "300"),
        "lemon": _ingredient("lemon", "200"),
    }
    values.update(overrides)
    return values


class TestPriceStoreVariants:
    def test_each_available_flavor_with_its_audience_price_in_order(self):
        rows = price_store_variants(
            _product(VAINILLA, CHOCO, LIMON_OFF),
            _ingredients(),
            SETTINGS,
            "revendedores",
        )
        assert [(row.variant.id, row.price) for row in rows] == [
            ("v-choco", Decimal(1300)),
            ("v-vainilla", Decimal(1000)),
        ]

    def test_consumer_list_applies_the_markup_per_flavor(self):
        rows = price_store_variants(
            _product(CHOCO), _ingredients(), SETTINGS, "consumidor_final"
        )
        assert rows[0].price == Decimal(1950)

    def test_flavor_with_an_unpriced_extra_is_left_out(self):
        rows = price_store_variants(
            _product(CHOCO, VAINILLA),
            _ingredients(cocoa=_ingredient("cocoa", "0")),
            SETTINGS,
            "revendedores",
        )
        assert [row.variant.id for row in rows] == ["v-vainilla"]

    def test_product_without_flavors_has_no_rows(self):
        assert (
            price_store_variants(_product(), _ingredients(), SETTINGS, "revendedores")
            == ()
        )

    def test_stock_is_not_computed_unless_asked(self):
        rows = price_store_variants(
            _product(CHOCO),
            _ingredients(cocoa=_ingredient("cocoa", "300", stock="0")),
            SETTINGS,
            "revendedores",
        )
        assert rows[0].in_stock is None

    def test_flavor_whose_extra_has_no_stock_is_out_of_stock(self):
        rows = price_store_variants(
            _product(CHOCO, VAINILLA),
            _ingredients(cocoa=_ingredient("cocoa", "300", stock="0")),
            SETTINGS,
            "revendedores",
            with_stock=True,
        )
        assert [(row.variant.id, row.in_stock) for row in rows] == [
            ("v-choco", False),
            ("v-vainilla", True),
        ]

    def test_base_without_stock_leaves_every_flavor_out_of_stock(self):
        rows = price_store_variants(
            _product(CHOCO, VAINILLA),
            _ingredients(flour=_ingredient("flour", "1000", stock="0.5")),
            SETTINGS,
            "revendedores",
            with_stock=True,
        )
        assert [row.in_stock for row in rows] == [False, False]


VAINILLA_OFF = Variant(
    name="Vainilla", available=False, position=1, id="v-vainilla-off"
)
CHOCO_OFF = Variant(
    name="Chocolate",
    extras=(_item("cocoa"),),
    available=False,
    position=0,
    id="v-choco-off",
)


class TestEveryFlavorTurnedOff:
    """PS4: shown as "Sin stock" while some turned-off flavor has a complete price."""

    def test_turned_off_flavors_with_a_price_are_shown_unsellable(self):
        rows = price_store_variants(
            _product(VAINILLA_OFF, CHOCO_OFF, LIMON_OFF),
            _ingredients(),
            SETTINGS,
            "revendedores",
        )
        assert [(row.variant.id, row.price, row.sellable) for row in rows] == [
            ("v-choco-off", Decimal(1300), False),
            ("v-vainilla-off", Decimal(1000), False),
            ("v-limon", Decimal(1200), False),
        ]

    def test_turned_off_flavors_are_never_in_stock(self):
        rows = price_store_variants(
            _product(CHOCO_OFF, VAINILLA_OFF),
            _ingredients(),
            SETTINGS,
            "revendedores",
            with_stock=True,
        )
        assert [row.in_stock for row in rows] == [False, False]

    def test_turned_off_flavor_without_a_complete_price_is_left_out(self):
        rows = price_store_variants(
            _product(CHOCO_OFF, VAINILLA_OFF),
            _ingredients(cocoa=_ingredient("cocoa", "0")),
            SETTINGS,
            "revendedores",
        )
        assert [row.variant.id for row in rows] == ["v-vainilla-off"]

    def test_no_complete_price_anywhere_leaves_no_rows(self):
        rows = price_store_variants(
            _product(CHOCO_OFF, LIMON_OFF),
            _ingredients(flour=_ingredient("flour", "0")),
            SETTINGS,
            "revendedores",
        )
        assert rows == ()

    def test_one_sellable_flavor_hides_the_turned_off_ones(self):
        rows = price_store_variants(
            _product(CHOCO, VAINILLA_OFF, LIMON_OFF),
            _ingredients(),
            SETTINGS,
            "revendedores",
        )
        assert [(row.variant.id, row.sellable) for row in rows] == [("v-choco", True)]

    def test_turned_on_flavor_without_a_price_keeps_the_product_hidden(self):
        """Only all-off shows "Sin stock": a missing price is not masked as it."""
        rows = price_store_variants(
            _product(CHOCO, VAINILLA_OFF),
            _ingredients(cocoa=_ingredient("cocoa", "0")),
            SETTINGS,
            "revendedores",
        )
        assert rows == ()


class TestCheapest:
    def test_lowest_price_wins(self):
        rows = price_store_variants(
            _product(CHOCO, VAINILLA), _ingredients(), SETTINGS, "revendedores"
        )
        assert cheapest(rows).variant.id == "v-vainilla"

    def test_tie_keeps_the_first_by_position(self):
        same = Variant(name="Natural", position=2, id="v-natural")
        rows = price_store_variants(
            _product(VAINILLA, same), _ingredients(), SETTINGS, "revendedores"
        )
        assert cheapest(rows).variant.id == "v-vainilla"
