"""Signed token of the "stop these emails" link (US-MAIL-01, S8).

`<user id, base64url>.<expiry, unix seconds>.<HMAC-SHA256, base64url>`. The
key is derived from SECRET_KEY and this purpose, so the token is useless for
anything else: it opens no session and names no other action.
"""

import base64
import binascii
import datetime
import hashlib
import hmac

UNSUBSCRIBE_TOKEN_TTL = datetime.timedelta(days=365)
_PURPOSE = b"order-status-emails:unsubscribe"


class InvalidUnsubscribeToken(ValueError):
    """Tampered, expired or malformed token."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(secret: str, payload: str) -> str:
    key = hmac.new(secret.encode("utf-8"), _PURPOSE, hashlib.sha256).digest()
    return _b64(hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest())


def make_unsubscribe_token(user_id: str, *, secret: str, now: datetime.datetime) -> str:
    expires = int((now + UNSUBSCRIBE_TOKEN_TTL).timestamp())
    payload = f"{_b64(user_id.encode('utf-8'))}.{expires}"
    return f"{payload}.{_signature(secret, payload)}"


def read_unsubscribe_token(token: str, *, secret: str, now: datetime.datetime) -> str:
    """The user id of a valid token; InvalidUnsubscribeToken otherwise."""
    parts = (token or "").split(".")
    if len(parts) != 3:
        raise InvalidUnsubscribeToken()
    user_part, expires, signature = parts
    payload = f"{user_part}.{expires}"
    try:
        expected = _signature(secret, payload)
    except UnicodeEncodeError as exc:
        raise InvalidUnsubscribeToken() from exc
    if not hmac.compare_digest(expected, signature):
        raise InvalidUnsubscribeToken()
    try:
        expiry = int(expires)
        user_id = _unb64(user_part).decode("utf-8")
    except (ValueError, binascii.Error) as exc:
        raise InvalidUnsubscribeToken() from exc
    if not user_id or now.timestamp() > expiry:
        raise InvalidUnsubscribeToken()
    return user_id
