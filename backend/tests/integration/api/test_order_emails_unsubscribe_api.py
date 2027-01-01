"""US-MAIL-01 T9 (S8): stop the order emails from the link, without a session."""

import datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.order_emails.router import unsubscribe_limiter
from core.config import settings
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.order_email_token import make_unsubscribe_token
from main import app
from session_support import login_as

PATH = "/api/v1/public/order-emails/unsubscribe"
EMAIL = "unsubscribe@example.com"


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _user(client, db_session):
    await login_as(client, email=EMAIL)
    return await SQLUserRepository(db_session).get_by_email(EMAIL)


def _token(user_id: str, *, now=None, secret=None) -> str:
    return make_unsubscribe_token(
        user_id,
        secret=secret or settings.SECRET_KEY,
        now=now or datetime.datetime.now(datetime.UTC),
    )


async def _emails_on(db_session, user_id: str) -> bool:
    db_session.expire_all()
    user = await SQLUserRepository(db_session).get_by_id(user_id)
    return user.order_status_emails


@pytest.mark.asyncio
async def test_get_shows_a_button_and_changes_nothing(client, db_session):
    user = await _user(client, db_session)
    response = await client.get(PATH, params={"token": _token(user.id)})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-store"
    assert '<form method="post"' in response.text
    assert "Dejar de recibir avisos" in response.text
    assert await _emails_on(db_session, user.id) is True


@pytest.mark.asyncio
async def test_post_turns_the_emails_off_and_confirms(client, db_session):
    user = await _user(client, db_session)
    response = await client.post(PATH, params={"token": _token(user.id)})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "Listo, ya no te vamos a mandar avisos de tus pedidos." in response.text
    assert "Podés volver a activarlos desde tu cuenta." in response.text
    assert f'href="{settings.PUBLIC_APP_URL}/profile"' in response.text
    assert await _emails_on(db_session, user.id) is False


@pytest.mark.asyncio
async def test_one_click_post_from_the_mail_client_works(client, db_session):
    """RFC 8058: the client POSTs List-Unsubscribe=One-Click to the same URL."""
    user = await _user(client, db_session)
    response = await client.post(
        PATH,
        params={"token": _token(user.id)},
        content="List-Unsubscribe=One-Click",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 200
    assert await _emails_on(db_session, user.id) is False


@pytest.mark.asyncio
async def test_posting_twice_is_fine(client, db_session):
    user = await _user(client, db_session)
    token = _token(user.id)
    assert (await client.post(PATH, params={"token": token})).status_code == 200
    assert (await client.post(PATH, params={"token": token})).status_code == 200
    assert await _emails_on(db_session, user.id) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["GET", "POST"])
async def test_a_bad_token_answers_400_without_naming_the_user(
    client, db_session, method
):
    user = await _user(client, db_session)
    tokens = [
        "not-a-token",
        _token(user.id, secret="another-secret-entirely-0123456789"),
        _token(
            user.id,
            now=datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=400),
        ),
    ]
    for token in tokens:
        response = await client.request(method, PATH, params={"token": token})
        assert response.status_code == 400
        assert response.headers["cache-control"] == "no-store"
        assert "El link no es válido o venció." in response.text
        assert EMAIL not in response.text
        assert user.id not in response.text
    assert await _emails_on(db_session, user.id) is True


@pytest.mark.asyncio
async def test_a_missing_token_answers_400(client):
    assert (await client.get(PATH)).status_code == 400
    assert (await client.post(PATH)).status_code == 400


@pytest.mark.asyncio
async def test_a_token_of_a_user_that_no_longer_exists_answers_400(client):
    token = _token("00000000-0000-0000-0000-000000000000")
    assert (await client.post(PATH, params={"token": token})).status_code == 400


@pytest.mark.asyncio
async def test_the_token_does_not_open_a_session(client, db_session):
    user = await _user(client, db_session)
    token = _token(user.id)
    response = await client.post(PATH, params={"token": token})
    assert "set-cookie" not in response.headers
    profile = await client.get(
        "/api/v1/profile", headers={"Authorization": f"Bearer {token}"}
    )
    assert profile.status_code == 401


@pytest.mark.asyncio
async def test_too_many_requests_from_one_ip_answer_429(client):
    for _ in range(unsubscribe_limiter.max_requests):
        await client.get(PATH, params={"token": "x"})
    response = await client.get(PATH, params={"token": "x"})
    assert response.status_code == 429
