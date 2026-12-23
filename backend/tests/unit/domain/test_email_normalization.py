"""One email normalization for every auth path (PR #172 review, point 5).

Register, login, recovery, Google sign-in/link and the lockout all use
``domain.auth.emails.normalize_email``: strip + lower. ``casefold`` would turn
"ß" into "ss" and a user registered with "ß" could never log in.
"""

import pytest

from domain.auth.emails import normalize_email
from domain.auth.passwords import hash_password
from domain.models import User, UserRole
from domain.use_cases import AuthenticateWithPassword, RegisterUser

STRONG = "MiGata2026"


class _MemoryUsers:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}

    async def get_by_email(self, email: str) -> User | None:
        return self.users.get(email)

    async def save(self, user: User) -> User:
        self.users[user.email] = user
        return user

    async def set_password_hash(self, user_id: str, password_hash: str) -> None:
        return None


def test_normalize_email_strip_and_lower():
    assert normalize_email("  USer@Example.COM ") == "user@example.com"


def test_normalize_email_keeps_sharp_s():
    assert normalize_email("Straße@Example.de") == "straße@example.de"


@pytest.mark.asyncio
async def test_user_registered_with_sharp_s_can_log_in():
    repo = _MemoryUsers()
    await RegisterUser(repo).execute(email="Straße@example.de", password=STRONG)
    user = await AuthenticateWithPassword(repo).execute(
        email=" STRAßE@example.de", password=STRONG
    )
    assert user.email == "straße@example.de"


@pytest.mark.asyncio
async def test_login_lookup_uses_shared_normalization():
    repo = _MemoryUsers()
    await repo.save(
        User(
            email="mixed@example.com",
            role=UserRole.CUSTOMER,
            password_hash=hash_password(STRONG),
        )
    )
    user = await AuthenticateWithPassword(repo).execute(
        email="  MIXED@Example.com ", password=STRONG
    )
    assert user.email == "mixed@example.com"
