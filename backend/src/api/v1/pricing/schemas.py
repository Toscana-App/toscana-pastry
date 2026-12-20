from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from api.v1.calc.schemas import MAX_MATERIAL_UNIT_OF_MEASURE
from api.v1.money import Money, Qty, Pct
from api.v1.request_limits import MAX_ADMIN_LIST_ITEMS

# The domain checks the unit against its allow-list (pricing.unit_family).
MAX_UNIT_LENGTH = MAX_MATERIAL_UNIT_OF_MEASURE

Audience = Literal["revendedores", "consumidor_final"]


class PreviewLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    qty: Qty = Field(gt=Decimal("0"))
    unit: str = Field(max_length=MAX_UNIT_LENGTH)
    price_per_purchase_unit: Money = Field(ge=0)
    purchase_unit: str = Field(max_length=MAX_UNIT_LENGTH)


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_items: Annotated[
        list[PreviewLineItem], Field(min_length=1, max_length=MAX_ADMIN_LIST_ITEMS)
    ]
    prep_minutes: int = Field(ge=0, le=1440)
    audience: Audience | None = None


class PreviewResponse(BaseModel):
    materials: Money
    waste: Money
    materials_con_merma: Money
    labor: Money
    gas: Money
    base: Money
    margin_pct: Pct
    final: Money
    rounded: Money
    audience: Audience


class AudiencePriceResponse(BaseModel):

    audience: Audience
    price: Money
