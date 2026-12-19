import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if not hits:
            self._hits.pop(key, None)
            hits = self._hits[key]
        if len(hits) >= self.max_requests:
            return False
        hits.append(now)
        return True

    def record(self, key: str) -> None:
        """Registra un hit sin chequear (p. ej. solo los fallos de login)."""
        self._hits[key].append(time.monotonic())

    def is_blocked(self, key: str) -> bool:
        """Peek sin registrar: ¿el key ya agotó el presupuesto de la ventana?"""
        now = time.monotonic()
        hits = self._hits.get(key)
        if not hits:
            return False
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if not hits:
            self._hits.pop(key, None)
            return False
        return len(hits) >= self.max_requests

    def retry_after(self, key: str) -> int:
        """Segundos hasta que el hit más antiguo salga de la ventana."""
        now = time.monotonic()
        hits = self._hits.get(key)
        if not hits:
            return 0
        while hits and now - hits[0] >= self.window_seconds:
            hits.popleft()
        if not hits:
            return 0
        return max(1, int(self.window_seconds - (now - hits[0])) + 1)

    def reset(self) -> None:
        self._hits.clear()

    def dependency(self):
        async def check(request: Request) -> None:
            ip = request.client.host if request.client else "unknown"
            if not self.allow(ip):
                # RF-P1-21 (F1, auditoría senior-backend 2026-12): el 429
                # SIEMPRE emite Retry-After — la FE lo usa para el countdown
                # de lockout y un 429 sin header lo rompería.
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Demasiadas solicitudes. Intentá de nuevo en un minuto.",
                    headers={"Retry-After": str(self.retry_after(ip))},
                )

        return check
