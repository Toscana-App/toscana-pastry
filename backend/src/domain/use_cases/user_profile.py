from domain.profile import UserProfile, clean_birthdate, clean_name, clean_phone
from domain.repositories import UserRepository


class UserNotFoundError(Exception):
    pass


class GetUserProfile:
    def __init__(self, repository: UserRepository):
        self._repository = repository

    async def execute(self, user_id: str) -> UserProfile:
        user = await self._repository.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError(f"El usuario {user_id} no existe")
        return UserProfile.from_user(user)


class UpdateUserProfile:
    def __init__(self, repository: UserRepository):
        self._repository = repository

    async def execute(
        self,
        user_id: str,
        first_name: str | None = None,
        last_name: str | None = None,
        birthdate: str | None = None,
        phone: str | None = None,
        order_status_emails: bool | None = None,
    ) -> UserProfile:
        user = await self._repository.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError(f"El usuario {user_id} no existe")
        updates: dict = {}
        if first_name is not None:
            updates["first_name"] = clean_name(first_name)
        if last_name is not None:
            updates["last_name"] = clean_name(last_name)
        if birthdate is not None:
            updates["birthdate"] = clean_birthdate(birthdate)
        if phone is not None:
            updates["phone"] = clean_phone(phone)
        if order_status_emails is not None:
            updates["order_status_emails"] = order_status_emails
        if not updates:
            return UserProfile.from_user(user)
        # Only the sent fields: a whole-user save would undo a concurrent
        # unsubscribe (review of #268).
        updated = await self._repository.update_profile(user_id, updates)
        if updated is None:
            raise UserNotFoundError(f"El usuario {user_id} no existe")
        return UserProfile.from_user(updated)
