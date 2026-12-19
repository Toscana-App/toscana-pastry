"""Hashing de contraseñas con argon2id (docs/specs/security.md §10).

- argon2id con salt por usuario; verificación en tiempo constante.
- Rehash transparente: parámetros de argon2-cffi por defecto; si algún día
  cambian, `check_needs_rehash` marca el hash para reemplazarlo en el próximo
  login exitoso.
- `DUMMY_HASH`: se verifica contra él cuando el email no existe o la cuenta
  no tiene contraseña, para no filtrar la existencia del usuario por timing.
"""

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from zxcvbn import zxcvbn as _zxcvbn_check

# RF-P1-19: 8..72 caracteres, sin composición adicional.
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 72

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (Argon2Error, ValueError):
        # InvalidHashError (hash corrupto en la fila) hereda de ValueError
        # en argon2-cffi: debe devolver False, nunca 500.
        return False


def check_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except (Argon2Error, ValueError):
        return True


def validate_password(password: str) -> None:
    """Valida la longitud (RF-P1-19). Lanza ValueError con mensaje en español."""
    if not (PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH):
        raise ValueError(
            f"La contraseña debe tener entre {PASSWORD_MIN_LENGTH} y "
            f"{PASSWORD_MAX_LENGTH} caracteres"
        )


# RF-P1-19 (odd/tasks/password-strength-zxcvbn.md): política en dos capas.
# El cliente (zxcvbn-ts + language-es) exige score >= 3; el servidor, cuyo
# diccionario no incluye español, impone el piso 2 ⇒ el cliente es siempre
# más estricto que el servidor: no existe el caso "pasó el meter y el
# servidor la rechaza". El piso protege a las llamadas directas a la API.
STRENGTH_MIN_SCORE = 2


class WeakPasswordError(Exception):
    """Fortaleza por debajo del piso de servidor (RF-P1-19: 422 password_too_weak)."""

    def __init__(self, suggestions: list[str]):
        self.suggestions = list(suggestions)
        super().__init__("La contraseña es demasiado débil para una cuenta segura.")


def validate_password_strength(
    password: str, user_inputs: list[str | None] | None = None
) -> None:
    """Fortaleza realista (zxcvbn) con contexto de identidad.

    Correr SIEMPRE después de `validate_password` (solo evalúa en rango
    8..72). `user_inputs` = datos propios del usuario (email, first_name):
    una contraseña derivada de ellos se penaliza como patrón.

    En rechazo levanta `WeakPasswordError` con sugerencias.
    """
    result = _zxcvbn_check(password, user_inputs=[u for u in (user_inputs or []) if u])
    if result["score"] < STRENGTH_MIN_SCORE:
        raise WeakPasswordError(result["feedback"]["suggestions"])


# Hash de una contraseña descartada: iguala el tiempo de verificación cuando
# el email no existe o la cuenta no tiene contraseña (anti-enumeración por timing).
DUMMY_HASH = _hasher.hash("toscana-dummy-hash-placeholder")
