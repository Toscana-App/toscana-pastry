
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LeadCreateRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    email: EmailStr = Field(..., max_length=320)
    customer_type: Literal["consumer", "business"]
    message: str = Field(..., min_length=1, max_length=2000)
    phone: str | None = Field(default=None, max_length=50)
    business_name: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=300)
    # Honeypot: hidden from people in the form, so only bots fill it in.
    website: str | None = Field(default=None, max_length=300)


class LeadResponse(BaseModel):

    id: str
    name: str
    email: str
    customer_type: str
    message: str
    phone: str | None = None
    business_name: str | None = None
    location: str | None = None
    read: bool = False
    created_at: datetime


class LeadListResponse(BaseModel):

    items: list[LeadResponse]
    total: int
    page: int
    page_size: int


class LeadReadPatch(BaseModel):

    model_config = ConfigDict(extra="forbid")

    read: bool


class LeadReadAllResponse(BaseModel):

    updated: int
