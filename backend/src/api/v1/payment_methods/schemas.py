"""Schemas of the transfer account and the payment methods (US-TRA-01)."""

import datetime
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from domain.bank_account import (
    MAX_NAME_LENGTH,
    BankAccountValidationError,
    TransferAccount,
    validate_account_name,
    validate_alias,
    validate_cbu,
    validate_holder_cuit,
)

# Room for a CBU pasted in groups of four ("2850 5909 ..."); the domain strips
# the spaces and checks the 22 digits.
MAX_CBU_INPUT_LENGTH = 30
MAX_ALIAS_INPUT_LENGTH = 40
MAX_CUIT_INPUT_LENGTH = 20
# Room for surrounding spaces; the domain trims and checks 100.
MAX_NAME_INPUT_LENGTH = MAX_NAME_LENGTH + 20
_INPUT_LIMITS: dict[str, int] = {
    "alias": MAX_ALIAS_INPUT_LENGTH,
    "cbu": MAX_CBU_INPUT_LENGTH,
    "holder_name": MAX_NAME_INPUT_LENGTH,
    "bank_name": MAX_NAME_INPUT_LENGTH,
    "holder_cuit": MAX_CUIT_INPUT_LENGTH,
}

# Same values as domain.order.PaymentMethod.
PaymentMethodName = Literal["mercadopago", "cash", "transfer"]


def _domain_check(check: Callable[[str], str], value: str) -> str:
    try:
        return check(value)
    except BankAccountValidationError as exc:
        # PydanticCustomError keeps the Spanish message without the
        # "Value error, " prefix that lib/api.ts would show.
        raise PydanticCustomError("transfer_account", str(exc)) from exc


class TransferAccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # max_length bounds the raw input (and the schema). The "before"
    # validators below run first and answer a long value in Spanish, so the
    # English Pydantic message never reaches the form (review of #264).
    alias: str = Field(max_length=MAX_ALIAS_INPUT_LENGTH)
    cbu: str = Field(max_length=MAX_CBU_INPUT_LENGTH)
    holder_name: str = Field(max_length=MAX_NAME_INPUT_LENGTH)
    bank_name: str = Field(max_length=MAX_NAME_INPUT_LENGTH)
    holder_cuit: str = Field(max_length=MAX_CUIT_INPUT_LENGTH)
    # The version the admin read (GET). When sent and someone saved since, the
    # PUT is a 409 with code "transfer_account_changed".
    version: int | None = Field(default=None, ge=1, strict=True)

    @field_validator(
        "alias", "cbu", "holder_name", "bank_name", "holder_cuit", mode="before"
    )
    @classmethod
    def _spanish_length(cls, value: object, info: ValidationInfo) -> object:
        limit = _INPUT_LIMITS[info.field_name]
        if isinstance(value, str) and len(value) > limit:
            raise PydanticCustomError(
                "transfer_account", f"Admite hasta {limit} caracteres"
            )
        return value

    @field_validator("alias")
    @classmethod
    def _alias(cls, value: str) -> str:
        return _domain_check(validate_alias, value)

    @field_validator("cbu")
    @classmethod
    def _cbu(cls, value: str) -> str:
        return _domain_check(validate_cbu, value)

    @field_validator("holder_name")
    @classmethod
    def _holder_name(cls, value: str) -> str:
        return _domain_check(
            lambda v: validate_account_name("holder_name", "el titular", v), value
        )

    @field_validator("bank_name")
    @classmethod
    def _bank_name(cls, value: str) -> str:
        return _domain_check(
            lambda v: validate_account_name("bank_name", "el banco", v), value
        )

    @field_validator("holder_cuit")
    @classmethod
    def _holder_cuit(cls, value: str) -> str:
        return _domain_check(validate_holder_cuit, value)


class TransferAccountPublic(BaseModel):
    alias: str
    cbu: str
    holder_name: str
    bank_name: str
    holder_cuit: str


def transfer_account_schema(account: TransferAccount) -> TransferAccountPublic:
    return TransferAccountPublic(
        alias=account.alias,
        cbu=account.cbu,
        holder_name=account.holder_name,
        bank_name=account.bank_name,
        holder_cuit=account.holder_cuit,
    )


class TransferAccountAdmin(TransferAccountPublic):
    updated_at: datetime.datetime
    updated_by: str | None = None
    version: int


class PaymentMethodsResponse(BaseModel):
    methods: list[PaymentMethodName]
    transfer_account: TransferAccountPublic | None = None
