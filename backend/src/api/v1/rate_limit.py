import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._last_sweep: float | None = None

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        self._sweep_stale(now)
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if len(hits) >= self.max_requests:
            return False
        hits.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()
        self._last_sweep = None

    def _sweep_stale(self, now: float) -> None:
        """Borra las claves sin hits dentro de la ventana.

        Corre como mucho una vez por ventana, así el costo queda amortizado
        y la memoria no crece con IPs que no vuelven.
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

    def dependency(self):
        async def check(request: Request) -> None:
            ip = request.client.host if request.client else "unknown"
            if not self.allow(ip):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Demasiadas solicitudes. Intentá de nuevo en un minuto.",
                )

        return check
