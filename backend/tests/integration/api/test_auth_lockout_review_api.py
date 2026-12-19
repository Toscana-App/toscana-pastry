"""Login lockout fixes from the PR #172 review (code-reviewer, Dec 19).

1. Concurrent requests cannot test more than ``max_failures`` passwords.
2. Memory: a successful login leaves no lockout entry behind.
3. A trusted device (``login_device`` cookie from a past login) is not locked
   out by failures from elsewhere; untrusted clients share one per-email
   budget, even from different IPs.
4. A successful password reset clears the lockout and trusts that browser.
5. One email normalization: a user registered with "ß" can log in.
"""

import asyncio
import re

import pytest
from httpx import ASGITransport, AsyncClient

from main import app
from data.db import get_db
from api.v1.auth import router as auth_router
from api.v1.auth.cookies import LOGIN_DEVICE_COOKIE
from api.v1.auth.dependencies import get_user_repository
from api.v1.auth.router import account_lockout, credential_auth_limiter, get_email_sender
from domain.email import EmailMessage
from domain.use_cases import InvalidCredentialsError

STRONG_A = "MiGata2026"
STRONG_B = "CabraVieja#47tostado"
WRONG = "Mala#12345"
TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")


class _CapturingSender:
    is_configured = True

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


@pytest.fixture
def auth_app(db_session):
    sender = _CapturingSender()
    credential_auth_limiter.reset()
    account_lockout.reset()

    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_email_sender] = lambda: sender
    yield app, sender
    app.dependency_overrides = {}
    account_lockout.reset()


def _client(app_, ip: str = "127.0.0.1", cookies: dict | None = None) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app_, client=(ip, 50000)),
        base_url="https://test",
        cookies=cookies,
    )


async def _login(ac: AsyncClient, email: str, password: str):
    return await ac.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )


async def _register(app_, email: str, password: str = STRONG_A) -> None:
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/register", json={"email": email, "password": password}
        )
    assert r.status_code == 201, r.text


async def _lock_untrusted(app_, email: str, ip: str = "203.0.113.9") -> None:
    async with _client(app_, ip=ip) as attacker:
        for _ in range(10):
            r = await _login(attacker, email, WRONG)
    assert r.status_code == 429


# --- 1. race ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_concurrent_logins_test_at_most_ten_passwords(auth_app, monkeypatch):
    app_, _ = auth_app
    verified: list[str] = []

    class _SlowFailingAuth:
        def __init__(self, user_repo) -> None:
            pass

        async def execute(self, email: str, password: str):
            verified.append(password)
            await asyncio.sleep(0.05)
            raise InvalidCredentialsError()

    class _NoUsers:
        async def get_by_email(self, email: str):
            await asyncio.sleep(0)
            return None

    monkeypatch.setattr(auth_router, "AuthenticateWithPassword", _SlowFailingAuth)
    # No shared DB session across the concurrent requests.
    app_.dependency_overrides[get_user_repository] = lambda: _NoUsers()
    async with _client(app_) as ac:
        responses = await asyncio.gather(
            *(_login(ac, "race@example.com", f"guess-{i}") for i in range(25))
        )
    statuses = sorted(r.status_code for r in responses)
    assert len(verified) == 10
    assert statuses.count(401) == 9
    assert statuses.count(429) == 16
    for r in responses:
        if r.status_code == 429:
            assert int(r.headers["retry-after"]) >= 1


@pytest.mark.asyncio
async def test_unexpected_error_does_not_leak_a_slot(auth_app, monkeypatch):
    app_, _ = auth_app

    class _BrokenAuth:
        def __init__(self, user_repo) -> None:
            pass

        async def execute(self, email: str, password: str):
            raise RuntimeError("db down")

    monkeypatch.setattr(auth_router, "AuthenticateWithPassword", _BrokenAuth)
    transport = ASGITransport(app=app_, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="https://test") as ac:
        for _ in range(12):
            r = await _login(ac, "broken@example.com", WRONG)
            assert r.status_code == 500
    assert account_lockout.begin("broken@example.com") is None


# --- 2. memory -----------------------------------------------------------------


@pytest.mark.asyncio
async def test_successful_login_leaves_no_lockout_entry(auth_app):
    app_, _ = auth_app
    await _register(app_, "clean@example.com")
    async with _client(app_) as ac:
        assert (await _login(ac, "clean@example.com", WRONG)).status_code == 401
        assert len(account_lockout) == 1
        assert (await _login(ac, "clean@example.com", STRONG_A)).status_code == 200
    assert len(account_lockout) == 0


# --- 3. lockout cannot be turned against the owner ------------------------------


@pytest.mark.asyncio
async def test_login_sets_trusted_device_cookie(auth_app):
    app_, _ = auth_app
    await _register(app_, "device@example.com")
    async with _client(app_) as ac:
        r = await _login(ac, "device@example.com", STRONG_A)
    assert r.status_code == 200
    device_cookie = next(
        h for h in r.headers.get_list("set-cookie") if h.startswith(LOGIN_DEVICE_COOKIE)
    ).lower()
    assert "httponly" in device_cookie
    assert "secure" in device_cookie
    assert "samesite=strict" in device_cookie
    assert "path=/api/v1/auth" in device_cookie


@pytest.mark.asyncio
async def test_attacker_cannot_lock_out_owner_trusted_device(auth_app):
    app_, _ = auth_app
    await _register(app_, "admin@example.com")
    async with _client(app_, ip="198.51.100.7") as owner:
        assert (await _login(owner, "admin@example.com", STRONG_A)).status_code == 200
        await _lock_untrusted(app_, "admin@example.com")
        r_typo = await _login(owner, "admin@example.com", WRONG)
        r_ok = await _login(owner, "admin@example.com", STRONG_A)
    assert r_typo.status_code == 401
    assert r_ok.status_code == 200


@pytest.mark.asyncio
async def test_untrusted_clients_share_one_budget_across_ips(auth_app):
    """Distributed brute force: 10 failures in total, not 10 per IP."""
    app_, _ = auth_app
    await _register(app_, "multi-ip@example.com")
    for i in range(10):
        async with _client(app_, ip=f"203.0.113.{i + 1}") as ac:
            r = await _login(ac, "multi-ip@example.com", WRONG)
    assert r.status_code == 429
    async with _client(app_, ip="203.0.113.200") as ac:
        r_next = await _login(ac, "multi-ip@example.com", STRONG_A)
    assert r_next.status_code == 429


@pytest.mark.asyncio
async def test_device_cookie_of_another_email_is_not_trusted(auth_app):
    app_, _ = auth_app
    await _register(app_, "mine@example.com")
    await _register(app_, "victim2@example.com")
    async with _client(app_) as ac:
        assert (await _login(ac, "mine@example.com", STRONG_A)).status_code == 200
        await _lock_untrusted(app_, "victim2@example.com")
        r = await _login(ac, "victim2@example.com", STRONG_A)
    assert r.status_code == 429


@pytest.mark.asyncio
async def test_forged_device_cookie_is_not_trusted(auth_app):
    app_, _ = auth_app
    await _register(app_, "forged@example.com")
    await _lock_untrusted(app_, "forged@example.com")
    async with _client(app_, cookies={LOGIN_DEVICE_COOKIE: "not-a-token"}) as ac:
        r = await _login(ac, "forged@example.com", STRONG_A)
    assert r.status_code == 429


@pytest.mark.asyncio
async def test_trusted_device_has_its_own_lockout(auth_app):
    app_, _ = auth_app
    await _register(app_, "own@example.com")
    async with _client(app_) as ac:
        assert (await _login(ac, "own@example.com", STRONG_A)).status_code == 200
        for _ in range(10):
            r = await _login(ac, "own@example.com", WRONG)
    assert r.status_code == 429
    async with _client(app_) as other:
        assert (await _login(other, "own@example.com", STRONG_A)).status_code == 200


# --- 4. reset unlocks ------------------------------------------------------------


@pytest.mark.asyncio
async def test_password_reset_clears_lockout(auth_app):
    app_, sender = auth_app
    await _register(app_, "olvido@example.com")
    await _lock_untrusted(app_, "olvido@example.com")
    async with _client(app_) as ac:
        r_rec = await ac.post(
            "/api/v1/auth/password-recovery", json={"email": "olvido@example.com"}
        )
        assert r_rec.status_code == 202
        token = TOKEN_RE.search(sender.sent[0].html).group(1)
        r_reset = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_B},
        )
    assert r_reset.status_code == 200
    assert r_reset.cookies.get(LOGIN_DEVICE_COOKIE)
    async with _client(app_, ip="192.0.2.50") as fresh:
        r_login = await _login(fresh, "olvido@example.com", STRONG_B)
    assert r_login.status_code == 200


# --- 5. one normalization ----------------------------------------------------------


@pytest.mark.asyncio
async def test_user_registered_with_sharp_s_can_log_in(auth_app):
    app_, _ = auth_app
    await _register(app_, "Straße@example.de")
    async with _client(app_) as ac:
        r = await _login(ac, "straße@example.de", STRONG_A)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "straße@example.de"


# --- review 2 (Dec 19), point 2: a password change revokes trusted devices ------


@pytest.mark.asyncio
async def test_password_reset_revokes_old_trusted_devices(auth_app):
    """A browser trusted before the reset counts on the shared budget after it."""
    app_, sender = auth_app
    await _register(app_, "revoke@example.com")
    async with _client(app_, ip="198.51.100.20") as old_browser:
        assert (await _login(old_browser, "revoke@example.com", STRONG_A)).status_code == 200
        async with _client(app_) as owner:
            await owner.post(
                "/api/v1/auth/password-recovery", json={"email": "revoke@example.com"}
            )
            token = TOKEN_RE.search(sender.sent[0].html).group(1)
            r_reset = await owner.post(
                "/api/v1/auth/reset-password",
                json={"token": token, "new_password": STRONG_B},
            )
            assert r_reset.status_code == 200
        for _ in range(10):
            r = await _login(old_browser, "revoke@example.com", WRONG)
    assert r.status_code == 429
    async with _client(app_, ip="192.0.2.77") as fresh:
        r_fresh = await _login(fresh, "revoke@example.com", STRONG_B)
    assert r_fresh.status_code == 429


@pytest.mark.asyncio
async def test_new_trusted_device_after_reset_works(auth_app):
    app_, sender = auth_app
    await _register(app_, "after-reset@example.com")
    async with _client(app_) as owner:
        await owner.post(
            "/api/v1/auth/password-recovery", json={"email": "after-reset@example.com"}
        )
        token = TOKEN_RE.search(sender.sent[0].html).group(1)
        await owner.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_B},
        )
        await _lock_untrusted(app_, "after-reset@example.com")
        r = await _login(owner, "after-reset@example.com", STRONG_B)
    assert r.status_code == 200
