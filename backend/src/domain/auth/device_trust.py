"""Trusted-device token for the login lockout (PR #172 review, point 3).

After a successful login (or password reset) the browser gets a signed,
HttpOnly ``login_device`` cookie bound to that email. A login that brings a
valid token for the same email is counted on its own budget, not on the
per-email budget shared by unknown clients. So an attacker can lock out
unknown clients of an account, but never a browser where the owner already
logged in (OWASP "device cookies" against account lockout abuse).

The token carries no email or hash in clear: only an HMAC of the normalized
email and the current password hash, a random id and an expiry, signed with
``SECRET_KEY``. Binding it to the password hash means a password change
(reset) revokes every device token issued before it, so whoever knew the old
password loses the extra budgets of the browsers they logged in from.
"""

import datetime
import hashlib
import hmac
import secrets

import jwt

from core.config import settings
from domain.auth.emails import normalize_email

DEVICE_TOKEN_TYPE = "login_device"  # noqa: S105 - token type, not a secret


def _credential_digest(email: str, password_hash: str) -> str:
    message = f"{normalize_email(email)}\0{password_hash}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def device_trust_seconds() -> int:
    return settings.LOGIN_DEVICE_TRUST_DAYS * 24 * 60 * 60


def create_device_token(email: str, password_hash: str) -> str:
    """Token for a browser where the owner just proved this password."""
    now = datetime.datetime.now(datetime.UTC)
    payload = {
        "type": DEVICE_TOKEN_TYPE,
        "ch": _credential_digest(email, password_hash),
        "jti": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + datetime.timedelta(seconds=device_trust_seconds()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def trusted_device_id(
    token: str | None, email: str, password_hash: str | None
) -> str | None:
    """Device id when ``token`` is valid for ``email`` and its current
    password hash, else ``None`` (no password: nothing to trust)."""
    if not token or not password_hash:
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
    digest = payload.get("ch")
    if not isinstance(digest, str) or not hmac.compare_digest(
        digest, _credential_digest(email, password_hash)
    ):
        return None
    device_id = payload.get("jti")
    return device_id if isinstance(device_id, str) and device_id else None
