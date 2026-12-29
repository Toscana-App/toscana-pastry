from dataclasses import replace
from typing import Optional

from domain.auth.emails import normalize_email
from domain.models import User
from domain.repositories import UserRepository


class GoogleLinkEmailMismatchError(ValueError):
    """The verified Google email does not belong to this local account."""


class GoogleLinkAlreadyLinkedError(ValueError):
    """One side of the pairing is already bound to a different account."""


class GoogleLink:
    def __init__(self, user_repository: UserRepository):
        self.user_repository = user_repository

    async def execute(
        self, user: User, google_id: str, google_email: Optional[str]
    ) -> User:
        if user.google_id == google_id:
            return user
        if user.google_id:
            raise GoogleLinkAlreadyLinkedError(
                "Esta cuenta ya está enlazada a otra cuenta de Google."
            )
        if normalize_email(google_email or "") != normalize_email(user.email):
            raise GoogleLinkEmailMismatchError(
                "El email de tu cuenta de Google no coincide con el de esta cuenta."
            )
        holder = await self.user_repository.get_by_google_id(google_id)
        if holder is not None:
            raise GoogleLinkAlreadyLinkedError(
                "Tu cuenta de Google ya está enlazada a otra cuenta."
            )
        linked = replace(user, google_id=google_id)
        await self.user_repository.save(linked)
        return linked
