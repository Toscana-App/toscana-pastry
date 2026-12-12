"""Request size cap and concurrency limit of the pdfgenerator (US-SEC-10 T5)."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from pdfgenerator import server
from pdfgenerator.body_size import BODY_TOO_LARGE_DETAIL
from pdfgenerator.server import (
    PDFGEN_LIMIT_CONCURRENCY,
    PDFGEN_MAX_REQUEST_BYTES,
    app,
)

client = TestClient(app)


def test_limits_are_named_constants():
    assert PDFGEN_MAX_REQUEST_BYTES == 6 * 1024 * 1024
    assert PDFGEN_LIMIT_CONCURRENCY == 8


def test_body_over_the_cap_is_413():
    response = client.post(
        "/render/weekly",
        content=b"x" * (PDFGEN_MAX_REQUEST_BYTES + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}


def test_chunked_body_over_the_cap_is_413():
    def chunks():
        for _ in range(PDFGEN_MAX_REQUEST_BYTES // (1024 * 1024) + 1):
            yield b"x" * (1024 * 1024)

    response = client.post(
        "/render/weekly",
        content=chunks(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413


def test_small_body_still_reaches_validation():
    response = client.post("/render/weekly", json={})

    assert response.status_code == 422


def test_run_passes_the_concurrency_limit_to_uvicorn(monkeypatch):
    monkeypatch.delenv("PDFGEN_HOST", raising=False)
    monkeypatch.delenv("PDFGEN_PORT", raising=False)
    with patch("uvicorn.run") as uvicorn_run:
        server.run()

    kwargs = uvicorn_run.call_args.kwargs
    assert kwargs["limit_concurrency"] == PDFGEN_LIMIT_CONCURRENCY
    assert kwargs["host"] == "127.0.0.1"
