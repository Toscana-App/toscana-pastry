"""In-process sliding window rate limiter (no Redis, see AGENTS.md).

Each limiter keeps the hits of every key in memory. Keys come from a key
function: by default the signed-in user's id, or the client IP for anonymous
requests (US-SEC-04). The client IP is the one uvicorn leaves in
``request.client``; behind a proxy, uvicorn must run with ``--proxy-headers``.

The 429 carries ``Retry-After`` (RF-P1-21, #172: the frontend uses it for the
countdown) and no ``X-RateLimit-*`` headers.
"""

import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, status

from api.v1.auth.cookies import ACCESS_COOKIE
from domain.auth.logic import decode_access_token

Clock = Callable[[], float]
KeyFunc = Callable[[Request], str]

# Upper bound on tracked keys per limiter, so memory stays flat under a flood of
# new keys. When full, the least recently seen key is evicted; a request is
# never rejected because the table is full.
DEFAULT_MAX_KEYS = 10_000

RATE_LIMITED_DETAIL = "Demasiadas solicitudes. Intentá de nuevo más tarde."

_BEARER_PREFIX = "Bearer "


def client_ip_key(request: Request) -> str:
    """Key by client IP, ignoring any session."""
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


def _access_token(request: Request) -> str | None:
    authorization = request.headers.get("authorization")
    if authorization and authorization.startswith(_BEARER_PREFIX):
        return authorization[len(_BEARER_PREFIX) :]
    return request.cookies.get(ACCESS_COOKIE)


def user_or_ip_key(request: Request) -> str:
    """Key by user id when the access token is valid, else by client IP.

    The token signature is verified, so a forged token falls back to the IP.
    There is no database read: the key only says who signed the request.
    """
    token = _access_token(request)
    if token:
        try:
            user_id = decode_access_token(token).get("sub")
        except ValueError:
            user_id = None
        if isinstance(user_id, str) and user_id:
            return f"user:{user_id}"
    return client_ip_key(request)


class SlidingWindowRateLimiter:
    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        *,
        key_func: KeyFunc = user_or_ip_key,
        clock: Clock | None = None,
        max_keys: int = DEFAULT_MAX_KEYS,
    ):
        if max_keys < 1:
            raise ValueError("max_keys must be at least 1")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._key_func = key_func
        self._clock = clock
        # Ordered by last access: the first key is the least recently seen.
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._last_sweep: float | None = None

    def _now(self) -> float:
        # Resolved on every call so tests that patch time.monotonic keep working.
        return self._clock() if self._clock is not None else time.monotonic()

    def allow(self, key: str) -> bool:
        now = self._now()
        self._sweep_stale(now)
        hits = self._hits_for(key)
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if len(hits) >= self.max_requests:
            return False
        hits.append(now)
        return True

    def record(self, key: str) -> None:
        """Count a hit without checking the budget (e.g. only failed logins)."""
        now = self._now()
        self._sweep_stale(now)
        self._hits_for(key).append(now)

    def is_blocked(self, key: str) -> bool:
        """Peek without counting: has the key used up its budget?"""
        hits = self._live_hits(key, self._now())
        return hits is not None and len(hits) >= self.max_requests

    def retry_after(self, key: str) -> int:
        """Seconds until the oldest hit leaves the window (0 when not blocked)."""
        now = self._now()
        hits = self._live_hits(key, now)
        if not hits:
            return 0
        return max(1, int(self.window_seconds - (now - hits[0])) + 1)

    def _live_hits(self, key: str, now: float) -> deque[float] | None:
        hits = self._hits.get(key)
        if hits is None:
            return None
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return None
        return hits

    def reset(self) -> None:
        self._hits.clear()
        self._last_sweep = None

    def _hits_for(self, key: str) -> deque[float]:
        hits = self._hits.get(key)
        if hits is not None:
            self._hits.move_to_end(key)
            return hits
        while len(self._hits) >= self.max_keys:
            self._hits.popitem(last=False)
        hits = deque()
        self._hits[key] = hits
        return hits

    def _sweep_stale(self, now: float) -> None:
        """Drop keys with no hits inside the window.

        Runs at most once per window, so the cost is amortized and memory does
        not grow with IPs that never come back.
        """
        if (
            self._last_sweep is not None
            and now - self._last_sweep < self.window_seconds
        ):
            return
        self._last_sweep = now
        stale = [
            key
            for key, hits in self._hits.items()
            if not hits or now - hits[-1] >= self.window_seconds
        ]
        for key in stale:
            del self._hits[key]

    def dependency(self) -> Callable[[Request], Awaitable[None]]:
        async def check(request: Request) -> None:
            key = self._key_func(request)
            if not self.allow(key):
                # RF-P1-21 (#172): every 429 carries Retry-After; the frontend
                # uses it for the lockout countdown.
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=RATE_LIMITED_DETAIL,
                    headers={"Retry-After": str(self.retry_after(key))},
                )

        return check
