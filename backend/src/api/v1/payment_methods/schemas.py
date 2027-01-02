"""Schemas of the transfer account and the payment methods (US-TRA-01)."""

import datetime
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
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

# Same values as domain.order.PaymentMethod.
PaymentMethodName = Literal["mercadopago", "cash", "transfer"]


def _domain_check(check: Callable[[str], str], value: str, max_length: int) -> str:
    if len(value) > max_length:
        raise PydanticCustomError(
            "transfer_account", f"Admite hasta {max_length} caracteres"
        )
    try:
        return check(value)
    except BankAccountValidationError as exc:
        # PydanticCustomError keeps the Spanish message without the
        # "Value error, " prefix that lib/api.ts would show.
        raise PydanticCustomError("transfer_account", str(exc)) from exc


class TransferAccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # No max_length here: Pydantic would answer in English. Each validator
    # caps the raw input first, with a Spanish message (review of #264).
    alias: str
    cbu: str
    holder_name: str
    bank_name: str
    holder_cuit: str
    # The version the admin read (GET). When sent and someone saved since, the
    # PUT is a 409 with code "transfer_account_changed".
    version: int | None = Field(default=None, ge=1, strict=True)

    @field_validator("alias")
    @classmethod
    def _alias(cls, value: str) -> str:
        return _domain_check(validate_alias, value, MAX_ALIAS_INPUT_LENGTH)

    @field_validator("cbu")
    @classmethod
    def _cbu(cls, value: str) -> str:
        return _domain_check(validate_cbu, value, MAX_CBU_INPUT_LENGTH)

    @field_validator("holder_name")
    @classmethod
    def _holder_name(cls, value: str) -> str:
        return _domain_check(
            lambda v: validate_account_name("holder_name", "el titular", v),
            value,
            MAX_NAME_INPUT_LENGTH,
        )

    @field_validator("bank_name")
    @classmethod
    def _bank_name(cls, value: str) -> str:
        return _domain_check(
            lambda v: validate_account_name("bank_name", "el banco", v),
            value,
            MAX_NAME_INPUT_LENGTH,
        )

    @field_validator("holder_cuit")
    @classmethod
    def _holder_cuit(cls, value: str) -> str:
        return _domain_check(validate_holder_cuit, value, MAX_CUIT_INPUT_LENGTH)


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
