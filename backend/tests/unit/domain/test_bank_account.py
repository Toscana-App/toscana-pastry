"""US-TRA-01 T1: transfer account validation (pure domain)."""

import dataclasses

import pytest

from domain.bank_account import (
    TRANSFER_ACCOUNT_FIELDS,
    BankAccountValidationError,
    TransferAccount,
    diff_transfer_accounts,
    validate_alias,
    validate_cbu,
)

# Fake values that pass the check digits; no real account.
VALID_CBU = "2850590909400012345675"
VALID_CVU = "0000003110000000001239"
VALID_CUIT = "20123456786"


def _account(**overrides) -> TransferAccount:
    values = {
        "alias": "toscana.pasteleria",
        "cbu": VALID_CBU,
        "holder_name": "Toscana SRL",
        "bank_name": "Banco de Prueba",
        "holder_cuit": VALID_CUIT,
    }
    values.update(overrides)
    return TransferAccount.create(**values)


def test_valid_cbu_and_cvu_pass():
    assert validate_cbu(VALID_CBU) == VALID_CBU
    assert validate_cbu(VALID_CVU) == VALID_CVU


def test_cbu_spaces_are_removed():
    spaced = " ".join(VALID_CBU[i : i + 4] for i in range(0, 22, 4))
    assert validate_cbu(spaced) == VALID_CBU


@pytest.mark.parametrize(
    "value",
    [
        VALID_CBU[:-1],  # 21 digits
        VALID_CBU + "1",  # 23 digits
        "28505909094000123456AB",  # letters
        "",
    ],
)
def test_cbu_with_wrong_length_or_letters_is_rejected(value):
    with pytest.raises(BankAccountValidationError) as exc:
        validate_cbu(value)
    assert exc.value.field == "cbu"
    assert "22 dígitos" in str(exc.value)


def test_cbu_with_wrong_first_check_digit_is_rejected():
    broken = VALID_CBU[:7] + str((int(VALID_CBU[7]) + 1) % 10) + VALID_CBU[8:]
    with pytest.raises(BankAccountValidationError) as exc:
        validate_cbu(broken)
    assert exc.value.field == "cbu"
    assert "verificador" in str(exc.value)


def test_cbu_with_wrong_second_check_digit_is_rejected():
    broken = VALID_CBU[:21] + str((int(VALID_CBU[21]) + 1) % 10)
    with pytest.raises(BankAccountValidationError) as exc:
        validate_cbu(broken)
    assert exc.value.field == "cbu"


def test_alias_is_normalized_to_lowercase():
    assert validate_alias("  Toscana.Pasteleria ") == "toscana.pasteleria"


@pytest.mark.parametrize(
    "value", ["abcde", "a" * 21, "tos_cana", "tos cana", "toscaña", ""]
)
def test_invalid_alias_is_rejected(value):
    with pytest.raises(BankAccountValidationError) as exc:
        validate_alias(value)
    assert exc.value.field == "alias"


@pytest.mark.parametrize("value", ["abcdef", "a" * 20, "mi-alias.123"])
def test_alias_length_bounds_pass(value):
    assert validate_alias(value) == value


def test_invalid_cuit_is_rejected():
    with pytest.raises(BankAccountValidationError) as exc:
        _account(holder_cuit="2012345678")
    assert exc.value.field == "holder_cuit"


def test_cuit_with_dashes_is_rejected_like_validate_cuit():
    with pytest.raises(BankAccountValidationError):
        _account(holder_cuit="20-12345678-6")


@pytest.mark.parametrize("field", ["holder_name", "bank_name"])
def test_blank_names_are_rejected(field):
    with pytest.raises(BankAccountValidationError) as exc:
        _account(**{field: "   "})
    assert exc.value.field == field


@pytest.mark.parametrize("field", ["holder_name", "bank_name"])
def test_names_longer_than_the_cap_are_rejected(field):
    with pytest.raises(BankAccountValidationError) as exc:
        _account(**{field: "x" * 101})
    assert exc.value.field == field


def test_create_normalizes_every_field():
    account = _account(
        alias="TOSCANA.PASTELERIA", holder_name="  Toscana SRL ", cbu=" " + VALID_CBU
    )
    assert account.alias == "toscana.pasteleria"
    assert account.holder_name == "Toscana SRL"
    assert account.cbu == VALID_CBU


def test_account_is_immutable():
    account = _account()
    with pytest.raises(dataclasses.FrozenInstanceError):
        account.alias = "otro.alias"  # type: ignore[misc]


def test_diff_lists_only_changed_fields_in_order():
    before = _account()
    after = _account(alias="nuevo.alias", bank_name="Otro Banco")
    assert diff_transfer_accounts(before, after) == [
        ("alias", "toscana.pasteleria", "nuevo.alias"),
        ("bank_name", "Banco de Prueba", "Otro Banco"),
    ]


def test_diff_without_changes_is_empty():
    assert diff_transfer_accounts(_account(), _account()) == []


def test_diff_from_nothing_lists_every_field():
    after = _account()
    changes = diff_transfer_accounts(None, after)
    assert [field for field, _, _ in changes] == list(TRANSFER_ACCOUNT_FIELDS)
    assert all(old is None for _, old, _ in changes)


# Review of #264: only ASCII digits, and the CUIT's check digit.


def test_a_cbu_with_fullwidth_or_arabic_digits_is_rejected():
    import pytest as _pytest

    from domain.bank_account import BankAccountValidationError, validate_cbu

    fullwidth = "".join(chr(ord(d) + 0xFEE0) for d in "2850590909400012345675")
    arabic = "".join(chr(ord(d) - ord("0") + 0x0660) for d in "2850590909400012345675")
    for value in (fullwidth, arabic):
        with _pytest.raises(BankAccountValidationError):
            validate_cbu(value)


def test_the_holder_cuit_needs_ascii_digits_and_a_valid_check_digit():
    import pytest as _pytest

    from domain.bank_account import BankAccountValidationError, validate_holder_cuit

    assert validate_holder_cuit("20123456786") == "20123456786"
    for value in (
        "20123456787",
        "".join(chr(ord(d) + 0xFEE0) for d in "20123456786"),
        "2012345678",
    ):
        with _pytest.raises(BankAccountValidationError) as exc:
            validate_holder_cuit(value)
        assert exc.value.field == "holder_cuit"


def test_a_wrong_cuit_check_digit_says_so():
    import pytest as _pytest

    from domain.bank_account import BankAccountValidationError, validate_holder_cuit

    with _pytest.raises(BankAccountValidationError) as exc:
        validate_holder_cuit("20123456787")
    assert (
        str(exc.value)
        == "El CUIT del titular no es válido: revisá el dígito verificador"
    )
