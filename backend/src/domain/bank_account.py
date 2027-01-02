"""Bank account the shop shows for transfer payments (US-TRA-01).

Pure validation: CBU/CVU with both check digits, alias and the holder's CUIT.
The values live only in the database (loaded by the admin); never in code or
environment variables.
"""

import datetime
import re
from dataclasses import dataclass, fields

CBU_LENGTH = 22
ALIAS_MIN_LENGTH = 6
ALIAS_MAX_LENGTH = 20
MAX_NAME_LENGTH = 100

# [0-9], not \d: \d also takes fullwidth and Arabic-Indic digits (review #264).
_CBU_RE = re.compile(rf"[0-9]{{{CBU_LENGTH}}}")
_CUIT_RE = re.compile(r"[0-9]{11}")
# AFIP modulo 11 weights for the first ten digits of a CUIT.
_CUIT_WEIGHTS = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
_ALIAS_RE = re.compile(r"[a-z0-9.\-]+")
# Weights of the BCRA algorithm: block 1 is bank + branch (7 digits) + check,
# block 2 is the account (13 digits) + check.
_BLOCK1_WEIGHTS = (7, 1, 3, 9, 7, 1, 3)
_BLOCK2_WEIGHTS = (3, 9, 7, 1, 3, 9, 7, 1, 3, 9, 7, 1, 3)


class BankAccountValidationError(ValueError):
    """A field of the transfer account is invalid; the message is Spanish."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def _check_digit(digits: str, weights: tuple[int, ...]) -> str:
    total = sum(
        int(digit) * weight for digit, weight in zip(digits, weights, strict=True)
    )
    return str((10 - total % 10) % 10)


def validate_cbu(value: str) -> str:
    """CBU or CVU: 22 digits (spaces ignored) with both check digits."""
    cbu = (value or "").replace(" ", "").strip()
    if not _CBU_RE.fullmatch(cbu):
        raise BankAccountValidationError(
            "cbu", "El CBU o CVU tiene que tener 22 dígitos"
        )
    first, second = cbu[:8], cbu[8:]
    if _check_digit(first[:7], _BLOCK1_WEIGHTS) != first[7] or (
        _check_digit(second[:13], _BLOCK2_WEIGHTS) != second[13]
    ):
        raise BankAccountValidationError(
            "cbu", "El CBU o CVU no es válido: revisá el dígito verificador"
        )
    return cbu


def validate_alias(value: str) -> str:
    """Alias: 6 to 20 characters among a-z, 0-9, '.' and '-' (lowercased)."""
    alias = (value or "").strip().lower()
    if not ALIAS_MIN_LENGTH <= len(alias) <= ALIAS_MAX_LENGTH or not (
        _ALIAS_RE.fullmatch(alias)
    ):
        raise BankAccountValidationError(
            "alias",
            "El alias tiene que tener de 6 a 20 caracteres: letras, números, "
            "punto o guion",
        )
    return alias


def validate_account_name(field: str, label: str, value: str) -> str:
    name = (value or "").strip()
    if not name:
        raise BankAccountValidationError(field, f"Completá {label}")
    if len(name) > MAX_NAME_LENGTH:
        raise BankAccountValidationError(
            field, f"{label.capitalize()} admite hasta {MAX_NAME_LENGTH} caracteres"
        )
    return name


def _cuit_check_digit(first_ten: str) -> int | None:
    """AFIP check digit; None when the rule gives 10 (no valid CUIT)."""
    total = sum(int(d) * w for d, w in zip(first_ten, _CUIT_WEIGHTS, strict=True))
    digit = 11 - total % 11
    if digit == 11:
        return 0
    return None if digit == 10 else digit


def validate_holder_cuit(value: str) -> str:
    cuit = (value or "").strip()
    if not _CUIT_RE.fullmatch(cuit):
        raise BankAccountValidationError(
            "holder_cuit", "El CUIT del titular tiene que tener 11 dígitos"
        )
    if _cuit_check_digit(cuit[:10]) != int(cuit[10]):
        raise BankAccountValidationError(
            "holder_cuit",
            "El CUIT del titular no es válido: revisá el dígito verificador",
        )
    return cuit


@dataclass(frozen=True)
class TransferAccount:
    """The single account customers transfer to."""

    alias: str
    cbu: str
    holder_name: str
    bank_name: str
    holder_cuit: str

    @classmethod
    def create(
        cls,
        *,
        alias: str,
        cbu: str,
        holder_name: str,
        bank_name: str,
        holder_cuit: str,
    ) -> "TransferAccount":
        return cls(
            alias=validate_alias(alias),
            cbu=validate_cbu(cbu),
            holder_name=validate_account_name("holder_name", "el titular", holder_name),
            bank_name=validate_account_name("bank_name", "el banco", bank_name),
            holder_cuit=validate_holder_cuit(holder_cuit),
        )


TRANSFER_ACCOUNT_FIELDS: tuple[str, ...] = tuple(
    field.name for field in fields(TransferAccount)
)


def diff_transfer_accounts(
    before: TransferAccount | None, after: TransferAccount
) -> list[tuple[str, str | None, str]]:
    """(field, old, new) for every field that changes, in declaration order."""
    changes: list[tuple[str, str | None, str]] = []
    for name in TRANSFER_ACCOUNT_FIELDS:
        old = getattr(before, name) if before is not None else None
        new = getattr(after, name)
        if old != new:
            changes.append((name, old, new))
    return changes


@dataclass(frozen=True)
class StoredTransferAccount:
    """The saved account with who changed it last and when."""

    account: TransferAccount
    updated_at: datetime.datetime
    updated_by_email: str | None
    version: int


class TransferAccountConflictError(Exception):
    """Someone else saved the account since this admin read it."""
