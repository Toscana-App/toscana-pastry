import pytest
from types import SimpleNamespace

from fastapi import HTTPException

from api.v1.auth.google import (
    GOOGLE_NONCE_MAX_PER_HOUR,
    GOOGLE_SIGNIN_MAX_PER_HOUR,
    ONE_HOUR_SECONDS,
    google_nonce_limiter,
    google_signin_limiter,
)
from api.v1.auth.router import credential_auth_limiter
from api.v1.pdf.router import public_pdf_limiter
from api.v1.rate_limit import SlidingWindowRateLimiter, client_ip_key


def test_google_limiters_are_distinct():
    assert google_nonce_limiter is not google_signin_limiter
    assert google_nonce_limiter is not public_pdf_limiter
    assert google_signin_limiter is not public_pdf_limiter


def test_nonce_limiter_budget_matches_security_spec():
    assert ONE_HOUR_SECONDS == 3600
    assert google_nonce_limiter.max_requests == GOOGLE_NONCE_MAX_PER_HOUR == 60
    assert google_nonce_limiter.window_seconds == ONE_HOUR_SECONDS


def test_signin_limiter_budget_matches_security_spec():
    assert google_signin_limiter.max_requests == GOOGLE_SIGNIN_MAX_PER_HOUR == 10
    assert google_signin_limiter.window_seconds == ONE_HOUR_SECONDS


def test_auth_router_has_no_router_wide_limiter():
    from api.v1.auth import router as auth_router_module
    from api.v1.auth.google import router as google_router

    assert not hasattr(auth_router_module, "auth_limiter")
    assert auth_router_module.router.dependencies == []
    assert google_router.dependencies == []



CREDENTIAL_ROUTES = (
    "/auth/login",
    "/auth/register",
    "/auth/password-recovery",
    "/auth/reset-password",
)


def _limiters_on(router, path: str) -> list:
    """Rate limiters that a route's own dependencies close over."""
    from api.v1.rate_limit import SlidingWindowRateLimiter

    route = next(r for r in router.routes if r.path == path)
    return [
        cell.cell_contents
        for dep in route.dependant.dependencies
        for cell in (getattr(dep.call, "__closure__", None) or ())
        if isinstance(cell.cell_contents, SlidingWindowRateLimiter)
    ]


def test_credential_routes_share_a_per_ip_limiter():
    from api.v1.auth import router as auth_router_module
    from api.v1.rate_limit import client_ip_key

    limiter = auth_router_module.credential_auth_limiter
    assert limiter._key_func is client_ip_key
    assert limiter.max_requests == auth_router_module.CREDENTIAL_AUTH_MAX_REQUESTS == 30
    assert limiter.window_seconds == auth_router_module.CREDENTIAL_AUTH_WINDOW_SECONDS == 120
    for path in CREDENTIAL_ROUTES:
        assert _limiters_on(auth_router_module.router, path) == [limiter], path


def test_session_routes_do_not_spend_the_credential_budget():
    from api.v1.auth import router as auth_router_module

    for path in ("/auth/me", "/auth/refresh", "/auth/logout"):
        assert _limiters_on(auth_router_module.router, path) == [], path


def test_credential_limiter_exhausts_after_budget_then_resets():
    credential_auth_limiter.reset()
    try:
        assert all(credential_auth_limiter.allow("tester") for _ in range(30))
        assert credential_auth_limiter.allow("tester") is False
    finally:
        credential_auth_limiter.reset()


@pytest.mark.asyncio
async def test_limiter_dependency_429_emits_retry_after():
    """RF-P1-21 (F1, auditoría senior-backend): el 429 de la dependency
    emite Retry-After — la FE lo asume para el countdown."""
    limiter = SlidingWindowRateLimiter(
        max_requests=2, window_seconds=120, key_func=client_ip_key
    )
    check = limiter.dependency()
    fake_request = SimpleNamespace(client=SimpleNamespace(host="1.2.3.4"))
    try:
        await check(fake_request)
        await check(fake_request)
        with pytest.raises(HTTPException) as exc_info:
            await check(fake_request)
        assert exc_info.value.status_code == 429
        headers = exc_info.value.headers or {}
        assert headers.get("Retry-After")
        assert 0 < int(headers["Retry-After"]) <= 120
    finally:
        limiter.reset()
