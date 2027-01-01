from decimal import Decimal

from domain.allergens import BudgetAllergens, visible_tags
from domain.budgets import IVA_PCT, Budget
from domain.pdf import format_money_peso

WHATSAPP_DAILY_LIMIT = 30


def normalize_e164_ar(phone: str) -> str:
    digits = "".join(c for c in phone if c.isdigit())
    if not digits:
        raise ValueError("El teléfono no contiene dígitos")
    if digits.startswith("0054"):
        digits = digits[2:]
    elif digits.startswith("054"):
        digits = digits[1:]
    if not digits.startswith("54"):
        if digits.startswith("0"):
            digits = digits[1:]
        if not digits.startswith("54"):
            digits = "54" + digits
    if not (12 <= len(digits) <= 13):
        raise ValueError(
            "Teléfono inválido para WhatsApp (esperado +54 con 10-11 dígitos locales)"
        )
    return digits


def mask_phone(e164: str) -> str:
    return f"+{e164[:2]} ** ****{e164[-2:]}"


def whatsapp_greeting(customer_name: str | None) -> str:
    name = (customer_name or "").strip()
    return f"Hola {name}:" if name else "Hola:"


def budget_whatsapp_message(
    budget: Budget,
    business_name: str,
    share_url: str,
    allergens: BudgetAllergens | None = None,
) -> str:
    business = business_name.strip() or "Toscana Pastry"
    allergens = allergens or BudgetAllergens()
    totals = budget.totals
    lines = [whatsapp_greeting(budget.customer_name), ""]
    lines.append(f"Te enviamos el presupuesto {budget.seq} de {business}.")
    if budget.delivery_address:
        lines.append(f"Entrega: {budget.delivery_address}")
    lines.append("Descargalo aqui:")
    lines.append(share_url)
    lines.append("")
    for item in budget.items:
        # An old budget may keep "Sin TACC" in its copy (decision 8).
        tags = visible_tags(item.tags)
        name = f"{item.display_name} ({', '.join(tags)})" if tags else item.display_name
        lines.append(f"- {item.qty} x {name} — {format_money_peso(item.line_selling)}")
        contains = allergens.line_for(item.product_id)
        if contains:
            lines.append(f"  {contains}")
    lines.append("")
    lines.append(f"Total: {format_money_peso(totals.total_venta)}")
    lines.append(
        f"IVA ({IVA_PCT.quantize(Decimal('1'))}%): {format_money_peso(totals.iva)} — "
        "costo aparte del total"
    )
    lines.append("")
    lines.append(f"Gracias! — {business}")
    return "\n".join(lines)
