import asyncio
import time

import pytest
from httpx import ASGITransport, AsyncClient

import main
from pg_support import make_test_engine


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=main.app), base_url="http://test"
    ) as ac:
        yield ac


@pytest.mark.asyncio
async def test_ready_returns_200_with_real_test_engine(client, monkeypatch):
    test_engine = make_test_engine()
    monkeypatch.setattr(main, "engine", test_engine)
    try:
        response = await client.get("/ready")
    finally:
        await test_engine.dispose()

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "db": True}


class _BrokenEngine:
    def connect(self):
        raise RuntimeError("secret connection detail password=hunter2")


@pytest.mark.asyncio
async def test_ready_returns_generic_503_when_probe_fails(client, monkeypatch):
    monkeypatch.setattr(main, "engine", _BrokenEngine())

    response = await client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "db": False}
    assert "hunter2" not in response.text
    assert "secret connection detail" not in response.text


class _HangingConnection:
    async def __aenter__(self):
        await asyncio.sleep(5)

    async def __aexit__(self, *exc):
        return False


class _HangingEngine:
    def connect(self):
        return _HangingConnection()


@pytest.mark.asyncio
async def test_ready_returns_503_within_bound_when_connect_hangs(client, monkeypatch):
    monkeypatch.setattr(main, "engine", _HangingEngine())

    started = time.monotonic()
    response = await client.get("/ready")
    elapsed = time.monotonic() - started

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "db": False}
    assert elapsed < 4.0


@pytest.mark.asyncio
async def test_health_unchanged_without_credentials(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}
