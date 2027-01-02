import datetime
from dataclasses import replace

import pytest

from domain.models import User, UserRole
from domain.profile import (
    ProfileValidationError,
    UserProfile,
    clean_birthdate,
    clean_name,
    clean_phone,
)
from domain.repositories import UserRepository
from domain.use_cases import GetUserProfile, UpdateUserProfile, UserNotFoundError


class FakeUserRepository(UserRepository):
    def __init__(self):
        self.users: dict[str, User] = {}

    async def get_by_email(self, email: str):
        for user in self.users.values():
            if user.email == email:
                return user
        return None

    async def get_by_google_id(self, google_id: str):
        for user in self.users.values():
            if user.google_id == google_id:
                return user
        return None

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)

    async def save(self, user: User) -> User:
        self.users[user.id] = user
        return user

    async def set_password_hash(self, user_id: str, password_hash: str) -> None:
        user = self.users.get(user_id)
        if user is not None:
            # User es frozen: se reconstruye con dataclasses.replace.
            self.users[user_id] = replace(user, password_hash=password_hash)

    async def set_order_status_emails(self, user_id: str, enabled: bool) -> bool:
        user = self.users.get(user_id)
        if user is None:
            return False
        self.users[user_id] = replace(user, order_status_emails=enabled)
        return True

    async def update_profile(self, user_id: str, values: dict):
        user = self.users.get(user_id)
        if user is None:
            return None
        self.users[user_id] = replace(user, **values)
        return self.users[user_id]

    async def get_all_by_role(self, role: UserRole):
        return [u for u in self.users.values() if u.role == role]

    async def get_all(self):
        return list(self.users.values())


def test_clean_name_trims_and_accepts_valid():
    assert clean_name("  María  ") == "María"
    assert clean_name("x") == "x"
    assert clean_name("x" * 60) == "x" * 60


def test_clean_name_rejects_empty_and_too_long():
    with pytest.raises(ProfileValidationError):
        clean_name("")
    with pytest.raises(ProfileValidationError):
        clean_name("   ")
    with pytest.raises(ProfileValidationError):
        clean_name("x" * 61)


PHONE_E164 = "+" + "543571499595"


def test_clean_phone_normalizes_to_e164():
    # Reutiliza la normalización existente (domain/whatsapp_provider):
    # se guarda en E.164 con código de país, el mismo formato que el checkout.
    assert clean_phone("3571 499595") == PHONE_E164
    # Ya en E.164 (formato que envía el cliente) → idempotente.
    assert clean_phone(PHONE_E164) == PHONE_E164
    # Sin + pero con código de país → solo antepone el +.
    assert clean_phone("543571499595") == PHONE_E164


def test_clean_phone_rejects_invalid():
    with pytest.raises(ProfileValidationError):
        clean_phone("")
    with pytest.raises(ProfileValidationError):
        clean_phone("12")
    with pytest.raises(ProfileValidationError):
        clean_phone("1234567890123456")
    with pytest.raises(ProfileValidationError):
        clean_phone("abc")


def test_clean_birthdate_accepts_valid_iso():
    assert clean_birthdate("1990-05-14") == datetime.date(1990, 5, 14)
    assert clean_birthdate("1900-01-01") == datetime.date(1900, 1, 1)
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    assert clean_birthdate(yesterday.isoformat()) == yesterday


def test_clean_birthdate_rejects_invalid_calendar_date():
    with pytest.raises(ProfileValidationError):
        clean_birthdate("2024-02-30")


def test_clean_birthdate_rejects_future():
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    with pytest.raises(ProfileValidationError):
        clean_birthdate(tomorrow.isoformat())
    with pytest.raises(ProfileValidationError):
        clean_birthdate("9999-12-31")


def test_clean_birthdate_rejects_year_before_1900():
    with pytest.raises(ProfileValidationError):
        clean_birthdate("1899-12-31")


def test_clean_birthdate_rejects_garbage():
    with pytest.raises(ProfileValidationError):
        clean_birthdate("hola")
    with pytest.raises(ProfileValidationError):
        clean_birthdate("14/05/1990")


def test_user_profile_onboarding_complete_requires_all_four():
    incomplete = UserProfile(
        first_name=None, last_name=None, birthdate=None, phone=None
    )
    assert incomplete.onboarding_complete is False
    missing_birthdate = UserProfile(
        first_name="María", last_name="González", birthdate=None, phone="3574123456"
    )
    assert missing_birthdate.onboarding_complete is False
    complete = UserProfile(
        first_name="María",
        last_name="González",
        birthdate=datetime.date(1990, 5, 14),
        phone="3574123456",
    )
    assert complete.onboarding_complete is True


def test_user_profile_from_user_maps_fields():
    user = User(
        email="a@b.com",
        first_name="María",
        last_name="González",
        birthdate=datetime.date(1990, 5, 14),
        phone="3574123456",
    )
    profile = UserProfile.from_user(user)
    assert profile.first_name == "María"
    assert profile.last_name == "González"
    assert profile.birthdate == datetime.date(1990, 5, 14)
    assert profile.phone == "3574123456"
    assert profile.onboarding_complete is True


@pytest.mark.asyncio
async def test_get_user_profile_returns_nulls_for_new_user():
    repo = FakeUserRepository()
    user = await repo.save(User(email="new@example.com"))
    profile = await GetUserProfile(repo).execute(user.id)
    assert profile.first_name is None
    assert profile.last_name is None
    assert profile.birthdate is None
    assert profile.phone is None
    assert profile.onboarding_complete is False


@pytest.mark.asyncio
async def test_get_user_profile_missing_user_raises():
    repo = FakeUserRepository()
    with pytest.raises(UserNotFoundError):
        await GetUserProfile(repo).execute("nope")


@pytest.mark.asyncio
async def test_update_user_profile_persists_and_completes():
    repo = FakeUserRepository()
    user = await repo.save(User(email="a@b.com"))
    profile = await UpdateUserProfile(repo).execute(
        user.id,
        first_name="María",
        last_name="González",
        birthdate="1990-05-14",
        phone="3574123456",
    )
    assert profile.onboarding_complete is True
    stored = await repo.get_by_id(user.id)
    assert stored.first_name == "María"
    assert stored.last_name == "González"
    assert stored.birthdate == datetime.date(1990, 5, 14)
    assert stored.phone == "+" + "543574123456"


@pytest.mark.asyncio
async def test_update_user_profile_is_partial():
    repo = FakeUserRepository()
    user = await repo.save(
        User(
            email="a@b.com",
            first_name="María",
            birthdate=datetime.date(1990, 5, 14),
            phone="3574123456",
        )
    )
    profile = await UpdateUserProfile(repo).execute(user.id, last_name="Pérez")
    assert profile.first_name == "María"
    assert profile.last_name == "Pérez"
    assert profile.onboarding_complete is True


@pytest.mark.asyncio
async def test_update_user_profile_normalizes_phone():
    repo = FakeUserRepository()
    user = await repo.save(User(email="a@b.com"))
    profile = await UpdateUserProfile(repo).execute(user.id, phone="3571 499595")
    # E.164 con código de país, el mismo formato que el checkout.
    assert profile.phone == PHONE_E164


async def test_update_user_profile_missing_user_raises():
    repo = FakeUserRepository()
    with pytest.raises(UserNotFoundError):
        await UpdateUserProfile(repo).execute("nope", first_name="María")


@pytest.mark.asyncio
async def test_update_user_profile_invalid_values_raise():
    repo = FakeUserRepository()
    user = await repo.save(User(email="a@b.com"))
    with pytest.raises(ProfileValidationError):
        await UpdateUserProfile(repo).execute(user.id, first_name="")
    with pytest.raises(ProfileValidationError):
        await UpdateUserProfile(repo).execute(user.id, phone="12")
    with pytest.raises(ProfileValidationError):
        await UpdateUserProfile(repo).execute(user.id, birthdate="2024-02-30")
    with pytest.raises(ProfileValidationError):
        await UpdateUserProfile(repo).execute(
            user.id,
            birthdate=(datetime.date.today() + datetime.timedelta(days=1)).isoformat(),
        )
    with pytest.raises(ProfileValidationError):
        await UpdateUserProfile(repo).execute(user.id, birthdate="1899-12-31")
    stored = await repo.get_by_id(user.id)
    assert stored.first_name is None
    assert stored.phone is None
    assert stored.birthdate is None
