import pytest
from types import SimpleNamespace

from fastapi import HTTPException

from api.v1.auth.router import auth_limiter
from api.v1.pdf.router import public_pdf_limiter
from api.v1.rate_limit import SlidingWindowRateLimiter


def test_auth_limiter_is_distinct_from_pdf_limiter():
    assert auth_limiter is not public_pdf_limiter


def test_auth_limiter_window_and_budget():
    assert auth_limiter.max_requests == 30
    assert auth_limiter.window_seconds == 120


def test_auth_limiter_exhausts_after_budget_then_resets():
    auth_limiter.reset()
    try:
        assert all(auth_limiter.allow("tester") for _ in range(30))
        assert auth_limiter.allow("tester") is False
    finally:
        auth_limiter.reset()


@pytest.mark.asyncio
async def test_limiter_dependency_429_emits_retry_after():
    """RF-P1-21 (F1, auditoría senior-backend): el 429 de la dependency global
    emite Retry-After — la FE lo asume para el countdown."""
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=120)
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
