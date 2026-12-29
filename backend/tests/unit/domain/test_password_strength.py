"""Fortaleza de contraseñas (RF-P1-19, spec odd/tasks/password-strength-zxcvbn.md).

Cubre: hashing argon2id, policy de longitud 8..72, zxcvbn con piso de
servidor STRENGTH_MIN_SCORE, errores, y tokens de recuperación.
"""

from datetime import UTC, datetime

import pytest

from domain.auth.passwords import (
    DUMMY_HASH,
    STRENGTH_MIN_SCORE,
    WeakPasswordError,
    check_needs_rehash,
    hash_password,
    validate_password,
    validate_password_strength,
    verify_password,
)
from domain.auth.reset_tokens import (
    RESET_TOKEN_TTL_SECONDS,
    generate_reset_token,
    hash_reset_token,
    reset_token_expires_at,
)

# --- policy de longitud 8..72 (RF-P1-19) ---------------------------------


def test_validate_password_rejects_7_chars():
    with pytest.raises(ValueError):
        validate_password("1234567")


def test_validate_password_accepts_boundaries():
    validate_password("12345678")  # 8
    validate_password("x" * 72)  # 72


def test_validate_password_rejects_73_chars():
    with pytest.raises(ValueError):
        validate_password("x" * 73)


# --- argon2id ------------------------------------------------------------


def test_hash_roundtrip_and_unique_salt():
    h1 = hash_password("CabraVieja#47tostado")
    h2 = hash_password("CabraVieja#47tostado")
    assert h1 != h2  # salt por usuario
    assert verify_password(h1, "CabraVieja#47tostado")
    assert not verify_password(h1, "otra-contra")


def test_verify_invalid_hash_returns_false():
    assert not verify_password("no-es-un-hash", "cualquiera")


def test_dummy_hash_does_not_verify_random_values():
    assert not verify_password(DUMMY_HASH, "cualquiera")
    assert not verify_password(DUMMY_HASH, "toscana-dummy-hash-placeholder"[:0] or "x")


def test_needs_rehash_false_for_fresh_hash():
    assert check_needs_rehash(hash_password("CabraVieja#47tostado")) is False


# --- zxcvbn: piso de servidor (STRENGTH_MIN_SCORE) ------------------------


def test_strength_floor_is_2():
    assert STRENGTH_MIN_SCORE == 2  # cliente exige 3; ver spec D1


@pytest.mark.parametrize(
    ("pw", "inputs"),
    [
        ("solaris8", []),  # score 1: palabra
        ("12345678", []),  # score 0: secuencia
        ("password1", []),  # score 0: común
        ("qwerty123", []),  # score 0: patrón de teclado
        (
            "gaspar@toscana.pa2026",
            ["gaspar@toscana.pa"],
        ),  # score 1: derivada de identidad
    ],
    ids=["word", "sequence", "common", "keyboard", "identity-derived"],
)
def test_weak_passwords_raise(pw, inputs):
    with pytest.raises(WeakPasswordError):
        validate_password_strength(pw, inputs)


@pytest.mark.parametrize(
    ("pw", "inputs"),
    [
        ("MiGata2026", []),  # score 3
        ("CabraVieja#47tostado", []),  # score 4
        ("xK9!mQ2#vL7@pR4z", []),  # score 4
    ],
    ids=["score3", "score4", "random"],
)
def test_strong_passwords_pass(pw, inputs):
    validate_password_strength(pw, inputs)


def test_identity_input_filters_none():
    # first_name None no rompe el scoring (se filtra).
    validate_password_strength("MiGata2026", ["gaspar@toscana.pa", None])


def test_weak_error_carries_suggestions():
    with pytest.raises(WeakPasswordError) as exc_info:
        validate_password_strength("solaris", [])
    suggestions = exc_info.value.suggestions
    assert isinstance(suggestions, list)
    assert suggestions and all(isinstance(s, str) for s in suggestions)


def test_weak_error_message_is_spanish():
    with pytest.raises(WeakPasswordError) as exc_info:
        validate_password_strength("solaris", [])
    assert "contraseña" in str(exc_info.value).lower()


# --- tokens de recuperación (RF-P1-16/17) ---------------------------------


def test_generate_reset_token_shape_and_uniqueness():
    t1, h1 = generate_reset_token()
    t2, h2 = generate_reset_token()
    assert len(t1) >= 43  # token_urlsafe(32)
    assert t1 != t2
    assert h1 != h2
    assert h1 == hash_reset_token(t1)  # hash determinista SHA-256


def test_hash_reset_token_is_sha256_hex():
    h = hash_reset_token("algun-token")
    assert len(h) == 64
    int(h, 16)  # es hex válido


def test_reset_token_ttl_is_one_hour():
    now = datetime.now(UTC)
    expires = reset_token_expires_at(now)
    assert (expires - now).total_seconds() == pytest.approx(RESET_TOKEN_TTL_SECONDS)
