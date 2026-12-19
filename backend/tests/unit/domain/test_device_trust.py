"""Trusted-device token for the login lockout (PR #172 review, point 3)."""

import datetime

import jwt

from core.config import settings
from domain.auth.device_trust import (
    DEVICE_TOKEN_TYPE,
    create_device_token,
    trusted_device_id,
)
from domain.auth.logic import create_access_token


def test_valid_token_for_same_email_gives_device_id():
    token = create_device_token("Owner@Example.com")
    assert trusted_device_id(token, " owner@example.com") is not None


def test_each_token_is_a_different_device():
    a = trusted_device_id(create_device_token("o@x.com"), "o@x.com")
    b = trusted_device_id(create_device_token("o@x.com"), "o@x.com")
    assert a != b


def test_token_of_another_email_is_not_trusted():
    token = create_device_token("mine@example.com")
    assert trusted_device_id(token, "victim@example.com") is None


def test_missing_or_garbage_token_is_not_trusted():
    assert trusted_device_id(None, "o@x.com") is None
    assert trusted_device_id("", "o@x.com") is None
    assert trusted_device_id("not-a-token", "o@x.com") is None


def test_access_token_is_not_a_device_token():
    token = create_access_token({"sub": "user-1"})
    assert trusted_device_id(token, "o@x.com") is None


def test_expired_token_is_not_trusted():
    past = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    valid = jwt.decode(
        create_device_token("o@x.com"),
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    expired = jwt.encode(
        {**valid, "exp": past, "type": DEVICE_TOKEN_TYPE},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    assert trusted_device_id(expired, "o@x.com") is None


def test_token_signed_with_another_key_is_not_trusted():
    valid = jwt.decode(
        create_device_token("o@x.com"),
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    forged = jwt.encode(valid, "other-secret-key-32-bytes-long!!", algorithm="HS256")
    assert trusted_device_id(forged, "o@x.com") is None


def test_token_does_not_carry_the_email_in_clear():
    token = create_device_token("owner@example.com")
    payload = jwt.decode(token, options={"verify_signature": False})
    assert "owner@example.com" not in str(payload)
