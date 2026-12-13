"""US-SAB-06: the flavor travels on order and budget lines (display_name)."""

import dataclasses
from decimal import Decimal

from data.pdf.client import budget_pdf_payload
from domain.budgets import Budget, BudgetItem
from domain.order import OrderItem as PortalOrderItem
from domain.orders import OrderItem as AdminOrderItem
from domain.pdf import budget_content_hash
from domain.variants import variant_display_name


def _budget_item(**overrides) -> BudgetItem:
    values = {
        "product_id": "p1",
        "product_name": "Budín mediano",
        "qty": 2,
        "unit_cost": Decimal("1000"),
        "unit_selling": Decimal("2000"),
        "id": "i1",
    }
    values.update(overrides)
    return BudgetItem(**values)


def _budget(item: BudgetItem) -> Budget:
    return Budget(
        customer_id="c1",
        customer_name="María",
        customer_phone="5493571234567",
        items=(item,),
        margin_pct=Decimal("100"),
        seq="#00001",
        version=1,
        status="enviado",
    )


class TestVariantDisplayName:
    def test_without_variant_is_the_product_name(self):
        assert variant_display_name("Budín mediano", None) == "Budín mediano"

    def test_with_variant_joins_with_a_middle_dot(self):
        assert (
            variant_display_name("Budín mediano", "Chocolate")
            == "Budín mediano · Chocolate"
        )

    def test_empty_variant_name_counts_as_none(self):
        assert variant_display_name("Budín mediano", "") == "Budín mediano"


class TestLineItemsCarryTheVariant:
    def test_portal_order_item_defaults_to_no_variant(self):
        item = PortalOrderItem(
            product_id="p1",
            product_name="Budín mediano",
            quantity=1,
            unit_price=Decimal("100"),
        )
        assert item.variant_id is None
        assert item.variant_name is None
        assert item.display_name == "Budín mediano"

    def test_portal_order_item_with_variant(self):
        item = PortalOrderItem(
            product_id="p1",
            product_name="Budín mediano",
            quantity=1,
            unit_price=Decimal("100"),
            variant_id="v1",
            variant_name="Chocolate",
        )
        assert item.display_name == "Budín mediano · Chocolate"

    def test_admin_order_item_with_and_without_variant(self):
        plain = AdminOrderItem(
            product_id="p1", qty=1, portions=6, product_name="Budín mediano"
        )
        flavored = dataclasses.replace(plain, variant_id="v1", variant_name="Limón")
        assert plain.variant_id is None
        assert plain.display_name == "Budín mediano"
        assert flavored.display_name == "Budín mediano · Limón"

    def test_budget_item_with_and_without_variant(self):
        assert _budget_item().display_name == "Budín mediano"
        assert (
            _budget_item(variant_id="v1", variant_name="Chocolate").display_name
            == "Budín mediano · Chocolate"
        )


class TestBudgetDocumentsUseDisplayName:
    def test_hash_of_a_budget_without_variants_is_unchanged(self):
        # Pinned before US-SAB-06: budgets already sent keep their hash.
        assert (
            budget_content_hash(_budget(_budget_item()), "Toscana", "Gracias")
            == "34ef662fed30ce6720c26dfae52a85a7863de0d6287e86c94fc016526273480e"
        )

    def test_hash_changes_with_the_variant(self):
        plain = budget_content_hash(_budget(_budget_item()), "Toscana", "Gracias")
        flavored = budget_content_hash(
            _budget(_budget_item(variant_id="v1", variant_name="Chocolate")),
            "Toscana",
            "Gracias",
        )
        assert plain != flavored

    def test_pdf_payload_names_the_variant(self):
        payload = budget_pdf_payload(
            _budget(_budget_item(variant_id="v1", variant_name="Chocolate")),
            "Toscana",
            "Gracias",
        )
        assert payload["items"][0]["product_name"] == "Budín mediano · Chocolate"

    def test_pdf_payload_without_variant_is_unchanged(self):
        payload = budget_pdf_payload(_budget(_budget_item()), "Toscana", "Gracias")
        assert payload["items"][0]["product_name"] == "Budín mediano"
