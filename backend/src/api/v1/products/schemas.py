from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api.v1.money import Money, Pct, Qty
from domain.allergens import Allergen
from domain.models import (
    MAX_PRODUCT_VARIANTS,
    MAX_RECIPE_LINES,
    VARIANT_NAME_MAX_LENGTH,
    VARIANT_NAME_MIN_LENGTH,
)

ProductDifficulty = Literal["simple", "intermedio", "complejo"]
RecipeUnit = Literal["kg", "g", "L", "ml", "unidad"]
ProductTag = Annotated[
    str, StringConstraints(min_length=1, max_length=30, strip_whitespace=True)
]
VariantName = Annotated[
    str,
    StringConstraints(
        min_length=VARIANT_NAME_MIN_LENGTH,
        max_length=VARIANT_NAME_MAX_LENGTH,
        strip_whitespace=True,
    ),
]


class RecipeItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient_id: str = Field(min_length=1, max_length=36)
    qty: Qty = Field(gt=0)
    unit: RecipeUnit


class VariantInput(BaseModel):
    """A variant ("sabor"); send ``id`` to keep an existing one, omit it to add."""

    model_config = ConfigDict(extra="forbid")

    id: Optional[str] = Field(default=None, min_length=1, max_length=36)
    name: VariantName
    available: bool = True
    extras: List[RecipeItemInput] = Field(
        default_factory=list, max_length=MAX_RECIPE_LINES - 1
    )


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    category: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=500)
    prep_time_min: Optional[int] = Field(default=None, ge=0, le=1440)
    servings: Optional[int] = Field(default=None, ge=1, le=999)
    difficulty: Optional[ProductDifficulty] = None
    tags: List[ProductTag] = Field(default_factory=list, max_length=10)
    recipe: List[RecipeItemInput] = Field(min_length=1, max_length=30)
    variants: List[VariantInput] = Field(
        default_factory=list, max_length=MAX_PRODUCT_VARIANTS
    )


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    description: Optional[str] = Field(default=None, max_length=500)
    prep_time_min: Optional[int] = Field(default=None, ge=0, le=1440)
    servings: Optional[int] = Field(default=None, ge=1, le=999)
    difficulty: Optional[ProductDifficulty] = None
    tags: Optional[List[ProductTag]] = Field(default=None, max_length=10)
    recipe: Optional[List[RecipeItemInput]] = Field(
        default=None, min_length=1, max_length=30
    )
    available: Optional[bool] = None
    variants: Optional[List[VariantInput]] = Field(
        default=None, max_length=MAX_PRODUCT_VARIANTS
    )
    # US-RES-01 S2: saving the list (even empty) marks the product reviewed.
    allergens: Optional[List[Allergen]] = Field(default=None, max_length=len(Allergen))


class ProductListItem(BaseModel):
    id: str
    name: str
    category: str
    price_final: Optional[Money] = None
    price_per_serving: Optional[Money] = None
    complete: bool
    available: bool
    image_url: Optional[str] = None
    image_placeholder: Optional[str] = None
    tags: List[str] = []
    variant_count: int = 0
    allergens: List[Allergen] = []
    allergens_reviewed: bool = False


class ProductListResponse(BaseModel):
    items: List[ProductListItem]
    total: int
    page: int
    page_size: int
    categories: List[str]


class PriceBreakdownResponse(BaseModel):
    materials: Money
    waste: Money
    materials_con_merma: Money
    labor: Money
    gas: Money
    base: Money
    margin_pct: Pct
    final: Money
    rounded: Money


class RecipeItemResponse(BaseModel):
    ingredient_id: str
    ingredient_name: str
    qty: Qty
    unit: str
    purchase_unit: Optional[str] = None
    price_per_unit: Optional[Money] = None
    line_cost: Optional[Money] = None
    missing: bool = False


class AudiencePricesResponse(BaseModel):
    revendedores: Money
    consumidor_final: Money


class VariantResponse(BaseModel):
    """A variant with its effective recipe price; derived on every read."""

    id: str
    name: str
    available: bool
    position: int
    extras: List[RecipeItemResponse]
    complete: bool
    missing_ingredients: List[str]
    price: Optional[PriceBreakdownResponse] = None
    price_per_serving: Optional[Money] = None
    prices: Optional[AudiencePricesResponse] = None


class VariantNamesResponse(BaseModel):
    names: List[str]


class ProductDetailResponse(BaseModel):
    id: str
    name: str
    category: str
    description: str
    prep_time_min: int
    servings: int
    difficulty: str
    complete: bool
    missing_ingredients: List[str]
    available: bool
    image_url: Optional[str] = None
    image_placeholder: Optional[str] = None
    tags: List[str] = []
    allergens: List[Allergen] = []
    allergens_reviewed: bool = False
    price: Optional[PriceBreakdownResponse] = None
    price_per_serving: Optional[Money] = None
    recipe: List[RecipeItemResponse]
    variants: List[VariantResponse] = []


class ProductTagCount(BaseModel):
    name: str
    count: int


class ProductTagsResponse(BaseModel):
    tags: List[ProductTagCount]


class ProductCategoryCount(BaseModel):
    name: str
    count: int


class ProductCategoriesResponse(BaseModel):
    categories: List[ProductCategoryCount]
