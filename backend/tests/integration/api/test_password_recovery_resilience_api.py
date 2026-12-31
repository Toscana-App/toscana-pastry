"""F4: recuperación de contraseña tras una caída de Resend.

La respuesta 202 no espera al envío (BackgroundTasks con sesión propia),
un envío fallido no invalida el link anterior, y un reset anula los
demás links vigentes.
"""

import asyncio
import json
import logging
import re

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.v1.auth.dependencies import get_password_recovery_session_factory
from api.v1.auth.router import get_email_sender
from data.db import get_db
from data.repositories.sql_password_reset_token_repository import (
    SQLPasswordResetTokenRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.auth.reset_tokens import hash_reset_token, reset_token_expires_at
from domain.email import EmailMessage, MailDeliveryError
from domain.use_cases.request_password_recovery import RequestPasswordRecovery
from main import app
from pg_support import make_test_engine

STRONG_A = "MiGata2026"
STRONG_B = "CabraVieja#47tostado"
TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")


class _CapturingSender:
    is_configured = True

    def __init__(self):
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


class _BrokenSender:
    is_configured = True

    async def send(self, message: EmailMessage) -> None:
        raise MailDeliveryError("status 403")


class _UnconfiguredSender:
    is_configured = False

    async def send(self, message: EmailMessage) -> None:
        raise MailDeliveryError("no configurado")


@pytest_asyncio.fixture
async def recovery_app(db_session):
    engine = make_test_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    sender = _CapturingSender()

    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_email_sender] = lambda: sender
    app.dependency_overrides[get_password_recovery_session_factory] = lambda: factory
    yield app, sender, factory
    app.dependency_overrides = {}
    await engine.dispose()


def _client(app_):
    return AsyncClient(transport=ASGITransport(app=app_), base_url="https://test")


async def _register(app_, email: str) -> None:
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/register", json={"email": email, "password": STRONG_A}
        )
    assert r.status_code == 201, r.text


async def _recover(app_, email: str):
    async with _client(app_) as ac:
        return await ac.post("/api/v1/auth/password-recovery", json={"email": email})


def _extract(sender: _CapturingSender, index: int = 0) -> str:
    match = TOKEN_RE.search(sender.sent[index].html)
    assert match, "token no encontrado en el email"
    return match.group(1)


async def _reset(app_, token: str, password: str = STRONG_B):
    async with _client(app_) as ac:
        return await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": password},
        )


@pytest.mark.asyncio
async def test_resend_caido_202_y_link_anterior_sigue_vigente(recovery_app):
    app_, sender, _ = recovery_app
    await _register(app_, "caido@example.com")
    assert (await _recover(app_, "caido@example.com")).status_code == 202
    first_token = _extract(sender)
    app.dependency_overrides[get_email_sender] = lambda: _BrokenSender()
    assert (await _recover(app_, "caido@example.com")).status_code == 202
    assert (await _reset(app_, first_token)).status_code == 200


@pytest.mark.asyncio
async def test_envio_ok_invalida_el_anterior_y_el_nuevo_sirve(recovery_app):
    app_, sender, _ = recovery_app
    await _register(app_, "ok@example.com")
    await _recover(app_, "ok@example.com")
    first_token = _extract(sender, 0)
    await _recover(app_, "ok@example.com")
    second_token = _extract(sender, 1)
    assert (await _reset(app_, first_token)).status_code == 400
    assert (await _reset(app_, second_token)).status_code == 200


@pytest.mark.asyncio
async def test_sin_proveedor_503_identico_para_conocido_y_desconocido(recovery_app):
    app_, _, _ = recovery_app
    await _register(app_, "conocido@example.com")
    app.dependency_overrides[get_email_sender] = lambda: _UnconfiguredSender()
    known = await _recover(app_, "conocido@example.com")
    unknown = await _recover(app_, "desconocido@example.com")
    assert known.status_code == 503
    assert unknown.status_code == 503
    assert known.json() == unknown.json()


@pytest.mark.asyncio
async def test_conocido_y_desconocido_mismo_status_y_cuerpo(recovery_app):
    app_, sender, _ = recovery_app
    await _register(app_, "existe@example.com")
    known = await _recover(app_, "existe@example.com")
    unknown = await _recover(app_, "no-existe@example.com")
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(sender.sent) == 1


@pytest.mark.asyncio
async def test_reset_anula_los_dem_y_links_vigentes(recovery_app, db_session):
    app_, _, factory = recovery_app
    await _register(app_, "doble@example.com")
    async with factory() as session:
        user = await SQLUserRepository(session).get_by_email("doble@example.com")
        repo = SQLPasswordResetTokenRepository(session)
        for token in ("tok-A-uno-123", "tok-B-dos-456"):
            await repo.create(
                user_id=str(user.id),
                token_hash=hash_reset_token(token),
                expires_at=reset_token_expires_at(),
            )
    assert (await _reset(app_, "tok-A-uno-123")).status_code == 200
    assert (await _reset(app_, "tok-B-dos-456")).status_code == 400


@pytest.mark.asyncio
async def test_fallo_posterior_se_loguea_sin_email(recovery_app, caplog):
    app_, _, _ = recovery_app
    await _register(app_, "privado@example.com")
    app.dependency_overrides[get_email_sender] = lambda: _BrokenSender()
    with caplog.at_level(logging.ERROR):
        assert (await _recover(app_, "privado@example.com")).status_code == 202
    relevant = [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith(("domain.", "data."))
    ]
    assert relevant, "se esperaba un log de error del envío"
    assert all("privado@example.com" not in text for text in relevant)


@pytest.mark.asyncio
async def test_respuesta_antes_del_envio_a_nivel_asgi(recovery_app):
    """http.response.body se emite mientras el sender sigue bloqueado.

    ASGITransport esperaría a las BackgroundTasks; por eso se maneja el
    scope ASGI a mano y se inspecciona el orden de los mensajes.
    """
    app_, _, _ = recovery_app
    await _register(app_, "lento@example.com")
    started = asyncio.Event()
    release = asyncio.Event()
    sent: list[EmailMessage] = []

    class _BlockingSender:
        is_configured = True

        async def send(self, message: EmailMessage) -> None:
            sent.append(message)
            started.set()
            await release.wait()

    app.dependency_overrides[get_email_sender] = lambda: _BlockingSender()
    body = json.dumps({"email": "lento@example.com"}).encode()
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/v1/auth/password-recovery",
        "raw_path": b"/api/v1/auth/password-recovery",
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"host", b"test"),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("test", 443),
    }
    received = False

    async def receive():
        nonlocal received
        if not received:
            received = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    messages: list[dict] = []

    async def send(message: dict) -> None:
        messages.append(message)

    task = asyncio.create_task(app(scope, receive, send))
    await asyncio.wait_for(started.wait(), timeout=5)
    body_messages = [m for m in messages if m["type"] == "http.response.body"]
    assert body_messages, "la respuesta llegó solo tras desbloquear el envío"
    assert json.loads(body_messages[0]["body"]) == {"sent": True}
    release.set()
    await asyncio.wait_for(task, timeout=5)
    assert len(sent) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("email", ["orden@example.com", "nadie@example.com"])
async def test_la_busqueda_del_usuario_ocurre_despues_de_responder(
    recovery_app, monkeypatch, email
):
    """Looking the user up before answering would let timing reveal accounts."""
    app_, _, _ = recovery_app
    await _register(app_, "orden@example.com")
    responded = False
    responded_at_lookup: list[bool] = []
    original = SQLUserRepository.get_by_email

    async def spy(self, address):
        responded_at_lookup.append(responded)
        return await original(self, address)

    async def observed_app(scope, receive, send):
        async def observed_send(message):
            nonlocal responded
            responded = responded or message["type"] == "http.response.body"
            await send(message)

        await app_(scope, receive, observed_send)

    monkeypatch.setattr(SQLUserRepository, "get_by_email", spy)
    assert (await _recover(observed_app, email)).status_code == 202

    assert responded_at_lookup == [True]


@pytest.mark.asyncio
async def test_envio_lento_no_revoca_un_link_mas_nuevo(recovery_app, db_session):
    """S7: el envío 1 termina después del 2; su revocación no mata el token 2."""
    app_, _, factory = recovery_app
    await _register(app_, "carrera@example.com")
    async with factory() as session:
        user = await SQLUserRepository(session).get_by_email("carrera@example.com")
    user_id = str(user.id)

    def builder(to: str, link: str) -> EmailMessage:
        return EmailMessage(to=to, subject="recuperación", html=f"link:{link}")

    started = asyncio.Event()
    release = asyncio.Event()
    captured: list[EmailMessage] = []

    class _SlowSender:
        is_configured = True

        async def send(self, message: EmailMessage) -> None:
            captured.append(message)
            started.set()
            await release.wait()

    async def _run(sender) -> None:
        async with factory() as session:
            use_case = RequestPasswordRecovery(
                SQLUserRepository(session),
                SQLPasswordResetTokenRepository(session),
                sender,
                "https://app.test",
                builder,
            )
            await use_case.execute("carrera@example.com")

    slow = asyncio.create_task(_run(_SlowSender()))
    await asyncio.wait_for(started.wait(), timeout=5)
    fast_sender = _CapturingSender()
    await _run(fast_sender)
    release.set()
    await slow

    first_token = TOKEN_RE.search(captured[0].html).group(1)
    second_token = _extract(fast_sender)
    async with factory() as session:
        repo = SQLPasswordResetTokenRepository(session)
        assert await repo.user_id_for_token(hash_reset_token(second_token)) == user_id
        assert await repo.user_id_for_token(hash_reset_token(first_token)) is None
