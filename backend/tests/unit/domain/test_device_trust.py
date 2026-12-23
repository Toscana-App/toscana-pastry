"""Trusted-device token for the login lockout (PR #172 review, point 3).

Review 2 (Dec 19), point 2: the token is bound to the current password hash,
so changing the password revokes every device token issued before it.
"""

import datetime

import jwt

from core.config import settings
from domain.auth.device_trust import (
    DEVICE_TOKEN_TYPE,
    create_device_token,
    trusted_device_id,
)
from domain.auth.logic import create_access_token

HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA"
NEW_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdDI$aGFzaDI"


def test_valid_token_for_same_email_gives_device_id():
    token = create_device_token("Owner@Example.com", HASH)
    assert trusted_device_id(token, " owner@example.com", HASH) is not None


def test_each_token_is_a_different_device():
    a = trusted_device_id(create_device_token("o@x.com", HASH), "o@x.com", HASH)
    b = trusted_device_id(create_device_token("o@x.com", HASH), "o@x.com", HASH)
    assert a != b


def test_token_of_another_email_is_not_trusted():
    token = create_device_token("mine@example.com", HASH)
    assert trusted_device_id(token, "victim@example.com", HASH) is None


def test_missing_or_garbage_token_is_not_trusted():
    assert trusted_device_id(None, "o@x.com", HASH) is None
    assert trusted_device_id("", "o@x.com", HASH) is None
    assert trusted_device_id("not-a-token", "o@x.com", HASH) is None


def test_access_token_is_not_a_device_token():
    token = create_access_token({"sub": "user-1"})
    assert trusted_device_id(token, "o@x.com", HASH) is None


def test_expired_token_is_not_trusted():
    past = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    valid = jwt.decode(
        create_device_token("o@x.com", HASH),
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    expired = jwt.encode(
        {**valid, "exp": past, "type": DEVICE_TOKEN_TYPE},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    assert trusted_device_id(expired, "o@x.com", HASH) is None


def test_token_signed_with_another_key_is_not_trusted():
    valid = jwt.decode(
        create_device_token("o@x.com", HASH),
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    forged = jwt.encode(valid, "other-secret-key-32-bytes-long!!", algorithm="HS256")
    assert trusted_device_id(forged, "o@x.com", HASH) is None


def test_token_does_not_carry_the_email_in_clear():
    token = create_device_token("owner@example.com", HASH)
    payload = jwt.decode(token, options={"verify_signature": False})
    assert "owner@example.com" not in str(payload)


def test_token_is_revoked_when_the_password_changes():
    token = create_device_token("o@x.com", HASH)
    assert trusted_device_id(token, "o@x.com", NEW_HASH) is None


def test_account_without_password_has_no_trusted_device():
    token = create_device_token("o@x.com", HASH)
    assert trusted_device_id(token, "o@x.com", None) is None


def test_token_does_not_carry_the_password_hash():
    token = create_device_token("o@x.com", HASH)
    payload = jwt.decode(token, options={"verify_signature": False})
    assert HASH not in str(payload)
