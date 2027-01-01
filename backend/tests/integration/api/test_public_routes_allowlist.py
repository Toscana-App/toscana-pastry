"""Regression for docs/specs/security.md §6: authenticated by default.

Every route in the OpenAPI schema that is not in PUBLIC_ROUTES must answer
401 when called without a session cookie or bearer token. The allow-list is
built from the routes the code actually serves (US-SEC-01, P15); adding a
public route means adding it here on purpose.
"""

import re

import pytest
from httpx import ASGITransport, AsyncClient

from data.db import get_db
from main import app

PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/ready"),
        # Google sign-in: nonce (login CSRF) and the ID token exchange.
        ("GET", "/api/v1/auth/google/nonce"),
        ("POST", "/api/v1/auth/google/signin"),
        # Email and password: login (password required), sign-up and recovery.
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/register"),
        ("POST", "/api/v1/auth/password-recovery"),
        ("POST", "/api/v1/auth/reset-password"),
        # Clears cookies and revokes the refresh family only if one is sent.
        ("POST", "/api/v1/auth/logout"),
        # Public contact form.
        ("POST", "/api/v1/leads"),
        # Mercado Pago webhook, authenticated by its HMAC signature.
        ("POST", "/api/v1/webhooks/mercadopago"),
        # Capability links: an unguessable token in the path is the credential.
        ("GET", "/api/v1/pdf/{token}"),
        ("GET", "/api/v1/public/orders/{token}"),
        # Stop the order emails: the signed token in the query string is the
        # credential and it only turns that preference off (US-MAIL-01 S8).
        ("GET", "/api/v1/public/order-emails/unsubscribe"),
        ("POST", "/api/v1/public/order-emails/unsubscribe"),
    }
)

PATH_PARAM = re.compile(r"\{[^}]+\}")
PATH_PARAM_PLACEHOLDER = "00000000-0000-0000-0000-000000000000"
HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete"})


def _openapi_routes() -> list[tuple[str, str]]:
    paths = app.openapi()["paths"]
    return sorted(
        (method.upper(), path)
        for path, operations in paths.items()
        for method in operations
        if method in HTTP_METHODS
    )


PROTECTED_ROUTES = [route for route in _openapi_routes() if route not in PUBLIC_ROUTES]


def test_public_routes_exist_in_openapi():
    assert PUBLIC_ROUTES <= set(_openapi_routes())


@pytest.mark.asyncio
async def test_protected_routes_reject_requests_without_session(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    unexpected: list[str] = []
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="https://test"
        ) as client:
            for method, path in PROTECTED_ROUTES:
                url = PATH_PARAM.sub(PATH_PARAM_PLACEHOLDER, path)
                response = await client.request(method, url)
                if response.status_code != 401:
                    unexpected.append(f"{method} {path} -> {response.status_code}")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert unexpected == [], "\n".join(unexpected)
