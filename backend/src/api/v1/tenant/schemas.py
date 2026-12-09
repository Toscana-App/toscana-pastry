from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CurrencyLiteral = Literal["ARS", "USD", "EUR", "UYU"]


class TenantCreate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    currency: CurrencyLiteral = "ARS"
    city: str | None = Field(default=None, max_length=120)


class TenantUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    currency: CurrencyLiteral | None = None
    city: str | None = Field(default=None, max_length=120)


class TenantOut(BaseModel):

    id: str
    user_id: str
    name: str
    currency: str
    city: str | None


class TenantResponse(BaseModel):

    tenant: TenantOut