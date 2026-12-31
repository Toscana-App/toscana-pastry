"""RequestPasswordRecovery: el builder del mail es inyectado (S4) y la
revocación de los links anteriores ocurre solo tras un envío OK (S2/S7)."""

import datetime

import pytest

from domain.email import EmailMessage, MailDeliveryError
from domain.models import User, UserRole
from domain.use_cases.request_password_recovery import RequestPasswordRecovery


class _Users:
    def __init__(self, user):
        self.user = user
        self.lookups = 0

    async def get_by_email(self, email):
        self.lookups += 1
        return self.user if self.user and self.user.email == email else None


class _Tokens:
    def __init__(self):
        self.created: list[dict] = []
        self.revocations: list[tuple] = []

    async def create(self, user_id, token_hash, expires_at):
        self.created.append(
            {"user_id": user_id, "token_hash": token_hash, "expires_at": expires_at}
        )

    async def revoke_others(
        self, user_id, *, except_token_hash=None, created_before=None
    ):
        self.revocations.append((user_id, except_token_hash, created_before))


class _Sender:
    is_configured = True

    def __init__(self, fail=False):
        self.sent: list[EmailMessage] = []
        self.fail = fail

    async def send(self, message: EmailMessage) -> None:
        if self.fail:
            raise MailDeliveryError("status 403")
        self.sent.append(message)


def _builder(to: str, link: str) -> EmailMessage:
    return EmailMessage(to=to, subject="recuperación", html=f"link:{link}")


def _uc(users, tokens, sender):
    return RequestPasswordRecovery(users, tokens, sender, "https://app.test", _builder)


@pytest.mark.asyncio
async def test_envio_ok_revoca_los_anteriores_con_corte():
    user = User(email="u@example.com", role=UserRole.CUSTOMER)
    users, tokens, sender = _Users(user), _Tokens(), _Sender()
    before = datetime.datetime.now(datetime.UTC)
    await _uc(users, tokens, sender).execute(" U@EXAMPLE.COM ")
    assert len(tokens.created) == 1
    assert len(sender.sent) == 1
    assert sender.sent[0].to == "u@example.com"
    assert "token=" in sender.sent[0].html
    assert len(tokens.revocations) == 1
    user_id, except_hash, created_before = tokens.revocations[0]
    assert user_id == str(user.id)
    assert except_hash == tokens.created[0]["token_hash"]
    assert before <= created_before <= datetime.datetime.now(datetime.UTC)


@pytest.mark.asyncio
async def test_envio_fallido_deja_vigente_el_link_anterior():
    user = User(email="u@example.com", role=UserRole.CUSTOMER)
    users, tokens, sender = _Users(user), _Tokens(), _Sender(fail=True)
    await _uc(users, tokens, sender).execute("u@example.com")
    # El token nuevo se crea (puede servir si Resend lo aceptó pese al error),
    # pero nada se revoca: el link anterior sigue siendo la única vía segura.
    assert len(tokens.created) == 1
    assert tokens.revocations == []


@pytest.mark.asyncio
async def test_email_desconocido_sin_efectos():
    users, tokens, sender = _Users(None), _Tokens(), _Sender()
    await _uc(users, tokens, sender).execute("nadie@example.com")
    assert tokens.created == []
    assert sender.sent == []
    assert tokens.revocations == []
    assert users.lookups == 1
