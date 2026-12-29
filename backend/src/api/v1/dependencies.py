import logging

from fastapi import Cookie, Depends, Header, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.auth.cookies import ACCESS_COOKIE
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.auth.logic import decode_access_token
from domain.models import User, UserRole

logger = logging.getLogger(__name__)

# One answer for every failed session check (docs/specs/security.md §6): the
# reason only goes to the log, so a client cannot tell which check failed.
INVALID_SESSION_DETAIL = "Sesión inválida o vencida"
# Role guards do not say which roles would have been allowed.
FORBIDDEN_DETAIL = "No tenés permiso para hacer esto"


def _invalid_session(reason: str) -> HTTPException:
    logger.info("auth rejected: %s", reason)
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_SESSION_DETAIL
    )


def _forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=FORBIDDEN_DETAIL)


async def set_rls_context(db: AsyncSession, user: User) -> None:
    bind = getattr(db, "bind", None)
    if bind is None or bind.dialect.name != "postgresql":
        return
    await db.execute(
        text(
            "SELECT set_config('app.current_user_id', :user_id, false),"
            " set_config('app.current_role', :role, false)"
        ),
        {"user_id": user.id, "role": user.role.value},
    )


async def set_rls_webhook_order(db: AsyncSession, order_id: str) -> None:
    bind = getattr(db, "bind", None)
    if bind is None or bind.dialect.name != "postgresql":
        return
    await db.execute(
        text("SELECT set_config('app.webhook_order_id', :order_id, false)"),
        {"order_id": order_id},
    )


async def get_current_user(
    authorization: str = Header(None),
    access_cookie: str | None = Cookie(None, alias=ACCESS_COOKIE),
    db: AsyncSession = Depends(get_db),
) -> User:
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
    elif access_cookie:
        token = access_cookie
    else:
        raise _invalid_session("missing token")

    try:
        payload = decode_access_token(token)
    except (ValueError, KeyError) as exc:
        raise _invalid_session(f"undecodable token ({exc})") from exc
    user_id: str | None = payload.get("sub")
    if user_id is None:
        raise _invalid_session("token without sub")

    user_repo = SQLUserRepository(db)
    user = await user_repo.get_by_id(user_id)
    if user is None:
        raise _invalid_session(f"unknown user_id={user_id}")
    await set_rls_context(db, user)
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise _forbidden()
    return current_user


def require_admin_or_audience(
    audience: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
) -> User:
    if audience is None and current_user.role != UserRole.ADMIN:
        raise _forbidden()
    return current_user


def require_role(*roles: UserRole):
    def _guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise _forbidden()
        return current_user

    return _guard
