"""Stop the order status emails from the mail's link (US-MAIL-01 T9, S8).

Public on purpose (`PUBLIC_ROUTES`): the signed token in the query string is
the only credential, and it only turns `users.order_status_emails` off. The
GET only shows a button, because mail scanners open links by themselves; the
POST applies it, which is also where RFC 8058 one-click unsubscribe lands.
"""

import datetime
import hashlib
from html import escape

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from api.v1.profile.router import get_user_repository
from api.v1.rate_limit import SlidingWindowRateLimiter, client_ip_key
from core.config import settings as app_settings
from domain.models import User
from domain.order_email_token import (
    InvalidUnsubscribeToken,
    read_unsubscribe_token,
    unverified_user_id,
)
from domain.repositories import UserRepository

router = APIRouter(prefix="/public/order-emails", tags=["order-emails"])


def _link_key(request: Request) -> str:
    """Key by the link itself, so customers behind one IP (a proxy, Gmail's
    one-click) do not share a limit; garbage falls back to the IP (review of
    #268). Only someone holding the link can spend its quota."""
    token = request.query_params.get("token") or ""
    if unverified_user_id(token) is None:
        return client_ip_key(request)
    return "unsub:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


unsubscribe_limiter = SlidingWindowRateLimiter(
    max_requests=20, window_seconds=60, key_func=_link_key
)
# A wide cap per IP on top, against a flood of made-up links.
unsubscribe_ip_limiter = SlidingWindowRateLimiter(
    max_requests=300, window_seconds=60, key_func=client_ip_key
)
_LIMITS = [
    Depends(unsubscribe_ip_limiter.dependency()),
    Depends(unsubscribe_limiter.dependency()),
]

_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    ),
}

_INVALID = "El link no es válido o venció."
_ASK = "¿Dejamos de mandarte avisos de tus pedidos por email?"
_DONE = "Listo, ya no te vamos a mandar avisos de tus pedidos."
_BACK = "Podés volver a activarlos desde tu cuenta."


def _page(title: str, body_html: str, status_code: int = 200) -> HTMLResponse:
    html = f"""<!DOCTYPE html>
<html lang="es-AR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Toscana · {escape(title)}</title>
</head>
<body style="margin:0;padding:48px 16px;background:#fbf8f6;color:#1c1718;font-family:Helvetica,Arial,sans-serif;">
<main style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:8px;padding:32px;">
<p style="margin:0 0 24px;font-weight:bold;">Toscana</p>
{body_html}
</main>
</body>
</html>"""
    return HTMLResponse(html, status_code=status_code, headers=_HEADERS)


def _account_link() -> str:
    href = escape(f"{app_settings.PUBLIC_APP_URL.rstrip('/')}/profile", quote=True)
    return f'<a href="{href}" style="color:#9c1d2a;">Ir a mi cuenta</a>'


def _invalid_page() -> HTMLResponse:
    return _page(
        "Link inválido",
        f'<h1 style="font-size:20px;margin:0 0 12px;">{_INVALID}</h1>'
        f'<p style="margin:0;">Podés cambiar los avisos desde tu cuenta. {_account_link()}</p>',
        status_code=400,
    )


async def _user(token: str | None, users: UserRepository) -> User | None:
    """The user of a valid link. The link is signed with when the emails were
    last turned on, so it stops working after turning them on again."""
    user_id = unverified_user_id(token or "")
    user = await users.get_by_id(user_id) if user_id else None
    if user is None:
        return None
    enabled_at = user.order_emails_enabled_at
    try:
        read_unsubscribe_token(
            token or "",
            secret=app_settings.SECRET_KEY,
            now=datetime.datetime.now(datetime.UTC),
            bound_to=enabled_at.isoformat() if enabled_at else "",
        )
    except InvalidUnsubscribeToken:
        return None
    return user


@router.get(
    "/unsubscribe",
    response_class=HTMLResponse,
    dependencies=_LIMITS,
)
async def show_unsubscribe(
    token: str | None = None,
    users: UserRepository = Depends(get_user_repository),
):
    if await _user(token, users) is None:
        return _invalid_page()
    return _page(
        "Avisos de pedidos",
        f'<h1 style="font-size:20px;margin:0 0 24px;">{_ASK}</h1>'
        # No action: the form posts back to this same URL, token included.
        '<form method="post">'
        '<button type="submit" style="background:#ff7078;color:#2a1215;border:0;'
        'border-radius:4px;padding:14px 24px;font-size:15px;font-weight:bold;cursor:pointer;">'
        "Dejar de recibir avisos</button>"
        "</form>",
    )


@router.post(
    "/unsubscribe",
    response_class=HTMLResponse,
    dependencies=_LIMITS,
)
async def apply_unsubscribe(
    token: str | None = None,
    users: UserRepository = Depends(get_user_repository),
):
    # The body (the browser form, or `List-Unsubscribe=One-Click`) carries
    # nothing we need: the token in the query string decides.
    user = await _user(token, users)
    if user is None or not await users.set_order_status_emails(user.id, False):
        return _invalid_page()
    return _page(
        "Avisos desactivados",
        f'<h1 style="font-size:20px;margin:0 0 12px;">{_DONE}</h1>'
        f'<p style="margin:0;">{_BACK} {_account_link()}</p>',
    )
