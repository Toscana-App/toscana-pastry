"""Trusted-device token for the login lockout (PR #172 review, point 3).

After a successful login (or password reset) the browser gets a signed,
HttpOnly ``login_device`` cookie bound to that email. A login that brings a
valid token for the same email is counted on its own budget, not on the
per-email budget shared by unknown clients. So an attacker can lock out
unknown clients of an account, but never a browser where the owner already
logged in (OWASP "device cookies" against account lockout abuse).

The token carries no email in clear: only an HMAC of the normalized email,
a random id and an expiry, signed with ``SECRET_KEY``.
"""

import datetime
import hashlib
import hmac
import secrets

import jwt

from core.config import settings
from domain.auth.emails import normalize_email

DEVICE_TOKEN_TYPE = "login_device"


def _email_digest(email: str) -> str:
    return hmac.new(
        settings.SECRET_KEY.encode(),
        normalize_email(email).encode(),
        hashlib.sha256,
    ).hexdigest()


def device_trust_seconds() -> int:
    return settings.LOGIN_DEVICE_TRUST_DAYS * 24 * 60 * 60


def create_device_token(email: str) -> str:
    now = datetime.datetime.now(datetime.UTC)
    payload = {
        "type": DEVICE_TOKEN_TYPE,
        "eh": _email_digest(email),
        "jti": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + datetime.timedelta(seconds=device_trust_seconds()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def trusted_device_id(token: str | None, email: str) -> str | None:
    """Device id when ``token`` is valid for ``email``, else ``None``."""
    if not token:
        return None
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require": ["exp", "jti"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("type") != DEVICE_TOKEN_TYPE:
        return None
    digest = payload.get("eh")
    if not isinstance(digest, str) or not hmac.compare_digest(
        digest, _email_digest(email)
    ):
        return None
    device_id = payload.get("jti")
    return device_id if isinstance(device_id, str) and device_id else None
