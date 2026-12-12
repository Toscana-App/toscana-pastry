from api.v1.auth.google import (
    GOOGLE_NONCE_MAX_PER_HOUR,
    GOOGLE_SIGNIN_MAX_PER_HOUR,
    ONE_HOUR_SECONDS,
    google_nonce_limiter,
    google_signin_limiter,
)
from api.v1.pdf.router import public_pdf_limiter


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
