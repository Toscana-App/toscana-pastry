from unittest.mock import patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from api.v1.auth.cookies import ACCESS_COOKIE
from api.v1.rate_limit import (
    SlidingWindowRateLimiter,
    client_ip_key,
    user_or_ip_key,
)
from domain.auth.logic import create_access_token


class TestSlidingWindowRateLimiter:
    def test_bloquea_al_superar_el_maximo(self):
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        assert limiter.allow("1.1.1.1")
        assert limiter.allow("1.1.1.1")
        assert not limiter.allow("1.1.1.1")

    def test_ips_distintas_son_independientes(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        assert limiter.allow("1.1.1.1")
        assert limiter.allow("2.2.2.2")

    def test_la_ventana_se_libera(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        with patch("api.v1.rate_limit.time.monotonic", return_value=100.0):
            assert limiter.allow("ip")
            assert not limiter.allow("ip")
        with patch("api.v1.rate_limit.time.monotonic", return_value=161.0):
            assert limiter.allow("ip")

    def test_purga_las_ips_que_no_vuelven(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        with patch("api.v1.rate_limit.time.monotonic", return_value=100.0):
            for i in range(50):
                assert limiter.allow(f"10.0.0.{i}")
        with patch("api.v1.rate_limit.time.monotonic", return_value=161.0):
            assert limiter.allow("otra-ip")
        assert set(limiter._hits) == {"otra-ip"}

    def test_no_purga_ips_dentro_de_la_ventana(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        with patch("api.v1.rate_limit.time.monotonic", return_value=100.0):
            assert limiter.allow("vieja")
        with patch("api.v1.rate_limit.time.monotonic", return_value=130.0):
            assert limiter.allow("reciente")
        with patch("api.v1.rate_limit.time.monotonic", return_value=161.0):
            assert limiter.allow("nueva")
            assert not limiter.allow("reciente")
        assert set(limiter._hits) == {"reciente", "nueva"}


class _FakeClock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class TestInjectableClockAndKeyCap:
    def test_usa_el_reloj_inyectado(self):
        clock = _FakeClock(100.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=1, window_seconds=60, clock=clock
        )
        assert limiter.allow("ip")
        assert not limiter.allow("ip")
        clock.now = 161.0
        assert limiter.allow("ip")

    def test_al_llegar_al_tope_desaloja_la_clave_mas_vieja(self):
        clock = _FakeClock(0.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=5, window_seconds=60, clock=clock, max_keys=3
        )
        for second, key in enumerate(["a", "b", "c"]):
            clock.now = float(second)
            assert limiter.allow(key)
        clock.now = 3.0
        assert limiter.allow("d")
        assert set(limiter._hits) == {"b", "c", "d"}

    def test_una_clave_usada_hace_poco_no_es_la_mas_vieja(self):
        clock = _FakeClock(0.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=5, window_seconds=60, clock=clock, max_keys=3
        )
        for second, key in enumerate(["a", "b", "c"]):
            clock.now = float(second)
            assert limiter.allow(key)
        clock.now = 3.0
        assert limiter.allow("a")
        clock.now = 4.0
        assert limiter.allow("d")
        assert set(limiter._hits) == {"a", "c", "d"}

    def test_nunca_rechaza_por_tope_lleno(self):
        clock = _FakeClock(0.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=1, window_seconds=60, clock=clock, max_keys=10
        )
        assert all(limiter.allow(f"10.0.{i // 256}.{i % 256}") for i in range(500))
        assert len(limiter._hits) <= 10

    def test_las_claves_bloqueadas_siguen_bloqueadas_si_no_se_desalojan(self):
        clock = _FakeClock(0.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=1, window_seconds=60, clock=clock, max_keys=3
        )
        assert limiter.allow("a")
        assert limiter.allow("b")
        assert not limiter.allow("a")

    def test_record_bloquea_una_clave_nueva_con_el_reloj_inyectado(self):
        # Login failures (#170) record hits on keys never seen by allow().
        clock = _FakeClock(0.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=2, window_seconds=60, clock=clock
        )
        limiter.record("a@b.c|1.1.1.1")
        assert not limiter.is_blocked("a@b.c|1.1.1.1")
        limiter.record("a@b.c|1.1.1.1")
        assert limiter.is_blocked("a@b.c|1.1.1.1")
        assert limiter.retry_after("a@b.c|1.1.1.1") == 61
        clock.now = 61.0
        assert not limiter.is_blocked("a@b.c|1.1.1.1")

    def test_record_respeta_el_tope_de_claves(self):
        clock = _FakeClock(0.0)
        limiter = SlidingWindowRateLimiter(
            max_requests=5, window_seconds=60, clock=clock, max_keys=2
        )
        for key in ["a", "b", "c"]:
            limiter.record(key)
        assert set(limiter._hits) == {"b", "c"}

    def test_tope_de_claves_invalido(self):
        with pytest.raises(ValueError):
            SlidingWindowRateLimiter(max_requests=1, window_seconds=60, max_keys=0)


def _request(
    ip: str = "1.1.1.1",
    cookies: dict[str, str] | None = None,
    authorization: str | None = None,
) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if cookies:
        cookie_header = "; ".join(f"{name}={value}" for name, value in cookies.items())
        headers.append((b"cookie", cookie_header.encode()))
    if authorization:
        headers.append((b"authorization", authorization.encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": headers,
            "client": (ip, 12345),
        }
    )


def _access_token(user_id: str) -> str:
    return create_access_token({"sub": user_id})


class TestKeyFunctions:
    def test_anonimo_se_identifica_por_ip(self):
        assert client_ip_key(_request("9.9.9.9")) == user_or_ip_key(_request("9.9.9.9"))
        assert user_or_ip_key(_request("9.9.9.9")) != user_or_ip_key(
            _request("8.8.8.8")
        )

    def test_usuario_autenticado_se_identifica_por_id(self):
        first = _request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-1")})
        same_user_other_ip = _request(
            "2.2.2.2", cookies={ACCESS_COOKIE: _access_token("u-1")}
        )
        assert user_or_ip_key(first) == user_or_ip_key(same_user_other_ip)

    def test_bearer_tambien_identifica_al_usuario(self):
        by_header = _request(
            "1.1.1.1", authorization=f"Bearer {_access_token('u-1')}"
        )
        by_cookie = _request("2.2.2.2", cookies={ACCESS_COOKIE: _access_token("u-1")})
        assert user_or_ip_key(by_header) == user_or_ip_key(by_cookie)

    def test_token_invalido_cae_a_la_ip(self):
        forged = _request("3.3.3.3", cookies={ACCESS_COOKIE: "no-es-un-jwt"})
        assert user_or_ip_key(forged) == client_ip_key(_request("3.3.3.3"))

    def test_un_usuario_no_puede_hacerse_pasar_por_una_ip(self):
        user = _request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("1.1.1.1")})
        assert user_or_ip_key(user) != client_ip_key(_request("1.1.1.1"))

    def test_client_ip_key_ignora_la_sesion(self):
        signed_in = _request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-1")})
        assert client_ip_key(signed_in) == client_ip_key(_request("1.1.1.1"))


class TestDependencyKeys:
    @pytest.mark.asyncio
    async def test_dos_usuarios_en_la_misma_ip_tienen_baldes_distintos(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        check = limiter.dependency()
        await check(_request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-1")}))
        await check(_request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-2")}))
        with pytest.raises(HTTPException) as exc:
            await check(
                _request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-1")})
            )
        assert exc.value.status_code == 429

    @pytest.mark.asyncio
    async def test_anonimos_comparten_balde_por_ip(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        check = limiter.dependency()
        await check(_request("1.1.1.1"))
        await check(_request("2.2.2.2"))
        with pytest.raises(HTTPException) as exc:
            await check(_request("1.1.1.1"))
        assert exc.value.status_code == 429

    @pytest.mark.asyncio
    async def test_limitador_por_ip_ignora_la_sesion(self):
        limiter = SlidingWindowRateLimiter(
            max_requests=1, window_seconds=60, key_func=client_ip_key
        )
        check = limiter.dependency()
        await check(_request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-1")}))
        with pytest.raises(HTTPException):
            await check(
                _request("1.1.1.1", cookies={ACCESS_COOKIE: _access_token("u-2")})
            )

    @pytest.mark.asyncio
    async def test_el_429_tiene_detail_en_espanol_sin_headers_de_cuota(self):
        limiter = SlidingWindowRateLimiter(max_requests=0, window_seconds=60)
        with pytest.raises(HTTPException) as exc:
            await limiter.dependency()(_request())
        assert exc.value.detail.startswith("Demasiadas solicitudes")
        # Only Retry-After (RF-P1-21, #172); nothing about the remaining quota.
        assert set(exc.value.headers or {}) == {"Retry-After"}
