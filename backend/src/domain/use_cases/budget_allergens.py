"""Allergens of a budget's products, read when its PDF or message is made (US-RES-01 S10)."""

from domain.allergens import DEFAULT_ALLERGEN_NOTICE, BudgetAllergens
from domain.budgets import Budget
from domain.repositories import ProductRepository, StorefrontSettingsRepository


async def load_budget_allergens(
    budget: Budget,
    products: ProductRepository,
    storefront: StorefrontSettingsRepository,
) -> BudgetAllergens:
    by_product = {}
    for product_id in dict.fromkeys(item.product_id for item in budget.items):
        product = await products.get(product_id)
        # A product deleted since the budget was made has no line.
        if product is not None and product.allergens:
            by_product[product_id] = product.allergens
    stored = await storefront.get()
    notice = stored.settings.allergen_notice if stored else DEFAULT_ALLERGEN_NOTICE
    return BudgetAllergens(by_product=by_product, notice=notice)
