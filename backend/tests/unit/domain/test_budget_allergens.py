"""US-RES-01 T6: "Contiene: …" in the budget PDF payload and the WhatsApp message."""

from decimal import Decimal

from data.pdf.client import budget_pdf_payload
from domain.allergens import Allergen, BudgetAllergens
from domain.budgets import Budget, derive_budget_items
from domain.pdf import budget_content_hash
from domain.whatsapp import budget_whatsapp_message


def _budget(tags=("Vegano", "Sin TACC")) -> Budget:
    items, _ = derive_budget_items(
        (
            ("p1", "Budín", 2, Decimal("100"), None, tags),
            ("p2", "Torta", 1, Decimal("200"), None, ()),
        ),
        Decimal("100"),
    )
    return Budget(
        customer_id="c1",
        customer_name="Ana",
        customer_phone="5493571234567",
        items=items,
        margin_pct=Decimal("100"),
        seq="#00001",
        version=1,
        status="enviado",
    )


ALLERGENS = BudgetAllergens(
    by_product={"p1": (Allergen.TREE_NUTS, Allergen.EGG)},
    notice="Puede contener <b>trazas</b>.",
)


def test_the_pdf_payload_lists_what_each_product_contains():
    payload = budget_pdf_payload(_budget(), "Toscana", "", ALLERGENS)
    first, second = payload["items"]
    assert first["contains"] == "Contiene: frutos secos, huevo"
    assert second["contains"] is None
    assert payload["allergen_notice"] == "Puede contener <b>trazas</b>."


def test_the_pdf_payload_drops_forbidden_tags_of_old_copies():
    payload = budget_pdf_payload(_budget(), "Toscana", "")
    assert payload["items"][0]["tags"] == ["Vegano"]
    assert payload["allergen_notice"] is None


def test_the_whatsapp_message_lists_what_each_product_contains():
    message = budget_whatsapp_message(
        _budget(), "Toscana", "https://x/pdf/t", ALLERGENS
    )
    assert "- 2 x Budín (Vegano) — " in message
    assert "  Contiene: frutos secos, huevo" in message
    assert "Sin TACC" not in message
    assert message.count("Contiene:") == 1


def test_the_pdf_cache_key_changes_with_the_allergens():
    budget = _budget()
    base = budget_content_hash(budget, "T", "", ALLERGENS)
    other = BudgetAllergens(
        by_product={"p1": (Allergen.TREE_NUTS,)}, notice=ALLERGENS.notice
    )
    assert base != budget_content_hash(budget, "T", "", other)
    assert base == budget_content_hash(budget, "T", "", ALLERGENS)
    assert base != budget_content_hash(
        budget, "T", "", BudgetAllergens(ALLERGENS.by_product, "Otro aviso")
    )
