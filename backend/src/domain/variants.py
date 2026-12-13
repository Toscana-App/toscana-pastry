"""Product variants (shown as "sabores"): effective recipe and resolution."""

from dataclasses import dataclass, replace

from domain.models import Product, RecipeItem, Variant

VARIANT_REQUIRED = "variant_required"
VARIANT_NOT_ALLOWED = "variant_not_allowed"
VARIANT_NOT_FOUND = "variant_not_found"
VARIANT_NOT_AVAILABLE = "variant_not_available"


class VariantError(ValueError):
    """A line asked for a variant the product can't sell; ``code`` is stable."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def with_variant(product: Product, variant: Variant | None) -> Product:
    """The product as sold with ``variant``: base recipe followed by its extras.

    The result has no variants, so pricing, cost and stock functions that walk
    ``product.recipe`` work on the effective recipe unchanged.
    """
    if variant is None:
        return product
    return replace(product, recipe=product.recipe + variant.extras, variants=())


def resolve_variant(product: Product, variant_id: str | None) -> Variant | None:
    """The live variant a line refers to, or ``None`` for a product without them."""
    if not product.variants:
        if variant_id is not None:
            raise VariantError(
                VARIANT_NOT_ALLOWED, f"El producto {product.name} no tiene sabores"
            )
        return None
    if variant_id is None:
        raise VariantError(
            VARIANT_REQUIRED, f"El producto {product.name} requiere elegir un sabor"
        )
    variant = next((v for v in product.variants if v.id == variant_id), None)
    if variant is None:
        raise VariantError(
            VARIANT_NOT_FOUND, f"El sabor no existe en el producto {product.name}"
        )
    if not variant.available:
        raise VariantError(
            VARIANT_NOT_AVAILABLE, f"El sabor {variant.name} no está disponible"
        )
    return variant


@dataclass(frozen=True)
class VariantDraft:
    """A variant as the admin sends it; ``id`` is set only for an existing one."""

    name: str
    extras: tuple[RecipeItem, ...] = ()
    available: bool = True
    id: str | None = None


VARIANT_NAME_SEPARATOR = " · "


def variant_display_name(product_name: str, variant_name: str | None) -> str:
    """Line label: "Budín mediano · Chocolate", or the bare product name.

    Lines without a flavor keep the exact name they always had, so budgets
    already sent keep their content hash.
    """
    if not variant_name:
        return product_name
    return f"{product_name}{VARIANT_NAME_SEPARATOR}{variant_name}"


def variant_error_message(code: str, product: Product, variant_id: str | None) -> str:
    """Spanish text of a variant error for the admin screens (orders, budgets)."""
    if code == VARIANT_REQUIRED:
        return f"El producto {product.name} requiere elegir un sabor"
    if code == VARIANT_NOT_ALLOWED:
        return f"El producto {product.name} no tiene sabores"
    variant = next((v for v in product.variants if v.id == variant_id), None)
    if code == VARIANT_NOT_AVAILABLE and variant is not None:
        return f"El sabor {variant.name} de {product.name} no está disponible"
    return f"El sabor elegido no existe para {product.name}"
