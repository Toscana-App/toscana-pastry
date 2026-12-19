"""Tokens de recuperación de contraseña (RF-P1-16/17).

El token opaco (`token_urlsafe(32)`) viaja una única vez, en el enlace del
email. La tabla guarda solo su SHA-256: una fuga de base de datos no permite
usar los tokens. TTL de 1 hora, de un solo uso.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

RESET_TOKEN_TTL_SECONDS = 3600


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_reset_token() -> tuple[str, str]:
    """Devuelve (token_opaco, token_hash) para almacenar."""
    token = secrets.token_urlsafe(32)
    return token, hash_reset_token(token)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def reset_token_expires_at(now: datetime | None = None) -> datetime:
    return (now or _utcnow()) + timedelta(seconds=RESET_TOKEN_TTL_SECONDS)
