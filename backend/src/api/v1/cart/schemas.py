
from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.v1.request_limits import MAX_ID_LENGTH
from domain.coupon import MAX_COUPON_CODE

MAX_BATCH_LINES = 10


class CartItemCreate(BaseModel):
    """Sets the quantity of one line (product + flavor). Used by the cart +/- buttons."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(max_length=MAX_ID_LENGTH)
    variant_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID_LENGTH)
    qty: int = Field(ge=1, le=999, description="Cantidad 1-999 (RF-P11-03)")


class CartBatchLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID_LENGTH)
    qty: int = Field(ge=1, le=999)


class CartBatchCreate(BaseModel):
    """Adds several flavors of one product in one go (US-SAB-03)."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(max_length=MAX_ID_LENGTH)
    lines: list[CartBatchLine] = Field(min_length=1, max_length=MAX_BATCH_LINES)

    @model_validator(mode="after")
    def _no_repeated_variant(self) -> "CartBatchCreate":
        variant_ids = [line.variant_id for line in self.lines]
        if len(variant_ids) != len(set(variant_ids)):
            raise ValueError("Cada sabor puede aparecer una sola vez")
        return self


class CouponApply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(max_length=MAX_COUPON_CODE)


class CartCouponOut(BaseModel):
    code: str
    type: str
    value: str


class CartItemOut(BaseModel):
    line_id: str
    product_id: str
    variant_id: str | None = None
    variant_name: str | None = None
    name: str
    unit_price: str
    qty: int
    total: str
    available: bool = True
    issue: str | None = None


class CartResponse(BaseModel):
    audience: str
    items: list[CartItemOut]
    subtotal: str
    total: str
    discount_amount: str
    coupon: CartCouponOut | None
