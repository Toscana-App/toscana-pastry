from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api.v1.auth import router as auth_router_module
from api.v1.auth.google import (
    GOOGLE_LINK_MAX_PER_HOUR,
    GOOGLE_NONCE_MAX_PER_HOUR,
    GOOGLE_SIGNIN_MAX_PER_HOUR,
    ONE_HOUR_SECONDS,
    google_link_limiter,
    google_nonce_limiter,
    google_signin_limiter,
)
from api.v1.auth.google import router as google_router
from api.v1.auth.router import (
    LOGIN_MAX_PER_HOUR,
    PASSWORD_RECOVERY_MAX_PER_HOUR,
    PASSWORD_RESET_MAX_PER_HOUR,
    REGISTER_MAX_PER_HOUR,
    login_limiter,
    password_recovery_limiter,
    password_reset_limiter,
    register_limiter,
)
from api.v1.pdf.router import public_pdf_limiter
from api.v1.rate_limit import (
    SlidingWindowRateLimiter,
    client_ip_key,
    user_or_ip_key,
)

_ENDPOINT_LIMITERS = (
    google_nonce_limiter,
    google_signin_limiter,
    google_link_limiter,
    login_limiter,
    register_limiter,
    password_recovery_limiter,
    password_reset_limiter,
)


def _route_limiter_checks(router, path: str, method: str) -> list:
    for route in router.routes:
        if route.path == path and method in route.methods:
            return [dep.call for dep in route.dependant.dependencies]
    raise AssertionError(f"route {method} {path} not found")


def test_every_endpoint_has_its_own_limiter():
    assert len({id(limiter) for limiter in _ENDPOINT_LIMITERS}) == len(
        _ENDPOINT_LIMITERS
    )
    assert all(limiter is not public_pdf_limiter for limiter in _ENDPOINT_LIMITERS)


def test_nonce_limiter_budget_matches_security_spec():
    assert ONE_HOUR_SECONDS == 3600
    assert google_nonce_limiter.max_requests == GOOGLE_NONCE_MAX_PER_HOUR == 60
    assert google_nonce_limiter.window_seconds == ONE_HOUR_SECONDS


def test_signin_limiter_budget_matches_security_spec():
    assert google_signin_limiter.max_requests == GOOGLE_SIGNIN_MAX_PER_HOUR == 10
    assert google_signin_limiter.window_seconds == ONE_HOUR_SECONDS


@pytest.mark.parametrize(
    ("limiter", "budget", "expected"),
    [
        (login_limiter, LOGIN_MAX_PER_HOUR, 30),
        (register_limiter, REGISTER_MAX_PER_HOUR, 10),
        (password_recovery_limiter, PASSWORD_RECOVERY_MAX_PER_HOUR, 5),
        (password_reset_limiter, PASSWORD_RESET_MAX_PER_HOUR, 10),
    ],
)
def test_password_flow_limiters_are_per_ip_and_per_hour(limiter, budget, expected):
    assert limiter.max_requests == budget == expected
    assert limiter.window_seconds == ONE_HOUR_SECONDS
    assert limiter._key_func is client_ip_key


def test_google_link_is_limited_per_signed_in_user():
    assert google_link_limiter.max_requests == GOOGLE_LINK_MAX_PER_HOUR == 10
    assert google_link_limiter.window_seconds == ONE_HOUR_SECONDS
    assert google_link_limiter._key_func is user_or_ip_key


@pytest.mark.parametrize(
    ("router", "path", "method", "limiter"),
    [
        (auth_router_module.router, "/auth/login", "POST", login_limiter),
        (auth_router_module.router, "/auth/register", "POST", register_limiter),
        (
            auth_router_module.router,
            "/auth/password-recovery",
            "POST",
            password_recovery_limiter,
        ),
        (
            auth_router_module.router,
            "/auth/reset-password",
            "POST",
            password_reset_limiter,
        ),
        (google_router, "/auth/google/nonce", "GET", google_nonce_limiter),
        (google_router, "/auth/google/signin", "POST", google_signin_limiter),
        (google_router, "/auth/google/link", "POST", google_link_limiter),
    ],
)
def test_limiter_is_attached_to_its_route(router, path, method, limiter):
    checks = _route_limiter_checks(router, path, method)

    assert any(
        getattr(check, "__qualname__", "").startswith(
            "SlidingWindowRateLimiter.dependency"
        )
        and check.__closure__
        and limiter in [cell.cell_contents for cell in check.__closure__]
        for check in checks
    )


def test_auth_router_has_no_router_wide_limiter():
    assert not hasattr(auth_router_module, "auth_limiter")
    assert auth_router_module.router.dependencies == []
    assert google_router.dependencies == []


@pytest.mark.asyncio
async def test_limiter_dependency_429_emits_retry_after():
    """RF-P1-21 (#172): the 429 carries Retry-After; the frontend uses it for
    the countdown."""
    limiter = SlidingWindowRateLimiter(
        max_requests=2, window_seconds=120, key_func=client_ip_key
    )
    check = limiter.dependency()
    fake_request = SimpleNamespace(client=SimpleNamespace(host="1.2.3.4"))
    await check(fake_request)
    await check(fake_request)
    with pytest.raises(HTTPException) as exc_info:
        await check(fake_request)

    assert exc_info.value.status_code == 429
    headers = exc_info.value.headers or {}
    assert 0 < int(headers["Retry-After"]) <= 120
