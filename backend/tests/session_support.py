"""Sign a test client in without HTTP.

The API only signs users in through Google (`POST /api/v1/auth/google/signin`),
so tests mint the session server side with the real `start_session` and put the
same cookies the API would set into the client's cookie jar (US-SEC-01).
"""

from collections.abc import AsyncGenerator, Awaitable
from inspect import isasyncgen, isawaitable

import httpx
from fastapi import Response
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.auth.cookies import set_session_cookies
from data.db import get_db
from data.repositories.sql_refresh_token_repository import SQLRefreshTokenRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.auth.sessions import SessionTokens, start_session
from domain.models import User
from main import app
from pg_support import make_test_engine

SESSION_COOKIE_URL = "/api/v1/auth/google/signin"


async def _find_or_create_user(
    session: AsyncSession, email: str | None, google_id: str | None
) -> User:
    users = SQLUserRepository(session)
    if google_id:
        user = await users.get_by_google_id(google_id)
    else:
        user = await users.get_by_email(email)
    if user is None:
        user = await users.save(User(email=email, google_id=google_id))
    return user


async def _issue(
    session: AsyncSession, email: str | None, google_id: str | None
) -> SessionTokens:
    user = await _find_or_create_user(session, email, google_id)
    return await start_session(SQLRefreshTokenRepository(session), str(user.id))


async def _issue_with_app_session(
    email: str | None, google_id: str | None
) -> SessionTokens:
    """Use the session the app would get for a request, so tests see one DB."""
    override = app.dependency_overrides.get(get_db)
    if override is None:
        engine = make_test_engine()
        try:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                return await _issue(session, email, google_id)
        finally:
            await engine.dispose()

    provided: (
        AsyncGenerator[AsyncSession, None] | Awaitable[AsyncSession] | AsyncSession
    )
    provided = override()
    if isasyncgen(provided):
        try:
            session = await anext(provided)
            return await _issue(session, email, google_id)
        finally:
            await provided.aclose()
    session = await provided if isawaitable(provided) else provided
    return await _issue(session, email, google_id)


async def login_as(
    client: httpx.AsyncClient,
    email: str | None = None,
    google_id: str | None = None,
) -> SessionTokens:
    """Find or create the user, start a session and store its cookies in `client`."""
    if not email and not google_id:
        raise ValueError("login_as needs an email or a google_id")
    tokens = await _issue_with_app_session(email, google_id)
    response = Response()
    set_session_cookies(response, tokens.access_token, tokens.refresh_token)
    client.cookies.extract_cookies(
        httpx.Response(
            200,
            headers=response.headers.raw,
            request=httpx.Request("POST", client.base_url.join(SESSION_COOKIE_URL)),
        )
    )
    return tokens
