import datetime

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


def test_clean_phone_normalizes_and_validates_digits():
    # Formato doméstico: código de área + número, sin 0 ni 15.
    assert clean_phone("3571 499595") == "3571499595"
    # Con 0 (prefijo troncal) y 15 (prefijo móvil) → se quitan.
    assert clean_phone("03571 15 499595") == "3571499595"
    assert clean_phone("0357 15 412-3456") == "3574123456"
    # Área de 3 y 2 dígitos.
    assert clean_phone("0351 15 612-3456") == "3516123456"
    assert clean_phone("022 15 612-3456") == "226123456"
    # Fijo sin 15 no se toca.
    assert clean_phone("011 4995-9595") == "1149959595"
    # Internacional +54 / 0054 → se reduce a formato doméstico.
    assert clean_phone("+54 357 15 499595") == "357499595"
    assert clean_phone("0054 357 15 499595") == "357499595"
    # Ya normalizado → invariante.
    assert clean_phone("3571499595") == "3571499595"
    with pytest.raises(ProfileValidationError):
        clean_phone("12")
    with pytest.raises(ProfileValidationError):
        clean_phone("1234567")
    assert clean_phone("12345678") == "12345678"
    with pytest.raises(ProfileValidationError):
        clean_phone("1234567890123456")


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
        clean_birthdate("2027-06-01")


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
    assert stored.phone == "3574123456"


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
    profile = await UpdateUserProfile(repo).execute(user.id, phone="0357 412-3456")
    # Se quita el 0 troncal: queda el formato doméstico.
    assert profile.phone == "3574123456"


@pytest.mark.asyncio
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
            user.id, birthdate=(datetime.date.today() + datetime.timedelta(days=1)).isoformat()
        )
    with pytest.raises(ProfileValidationError):
        await UpdateUserProfile(repo).execute(user.id, birthdate="1899-12-31")
    stored = await repo.get_by_id(user.id)
    assert stored.first_name is None
    assert stored.phone is None
    assert stored.birthdate is None