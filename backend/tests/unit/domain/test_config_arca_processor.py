"""Server-only configuration for the arca-processor proxy.

The ARCA token lives only in the backend (``ARCA_API_TOKEN``); the browser
never sees it. Without config the proxy answers 503, it does not crash the API.
"""

import importlib

import pytest

import core.config as cfg
from core.config import Settings


@pytest.fixture(autouse=True)
def _restore_config():
    yield
    importlib.reload(cfg)


def test_arca_processor_defaults(monkeypatch):
    monkeypatch.delenv("ARCA_PROCESSOR_URL", raising=False)
    monkeypatch.delenv("ARCA_API_TOKEN", raising=False)
    monkeypatch.delenv("ARCA_PROCESSOR_TIMEOUT_SECONDS", raising=False)

    reloaded = importlib.reload(cfg)

    assert reloaded.Settings.ARCA_PROCESSOR_URL == "http://127.0.0.1:8200/api"
    assert reloaded.Settings.ARCA_API_TOKEN == ""
    assert reloaded.Settings.ARCA_PROCESSOR_TIMEOUT_SECONDS == 120.0


def test_arca_processor_reads_env(monkeypatch):
    monkeypatch.setenv("ARCA_PROCESSOR_URL", " http://arca:3000/api ")
    monkeypatch.setenv("ARCA_API_TOKEN", " secret-token ")
    monkeypatch.setenv("ARCA_PROCESSOR_TIMEOUT_SECONDS", "45")

    reloaded = importlib.reload(cfg)

    assert reloaded.Settings.ARCA_PROCESSOR_URL == "http://arca:3000/api"
    assert reloaded.Settings.ARCA_API_TOKEN == "secret-token"
    assert reloaded.Settings.ARCA_PROCESSOR_TIMEOUT_SECONDS == 45.0


def test_startup_rejects_a_non_positive_arca_timeout():
    settings = Settings()
    settings.ENVIRONMENT = "dev"
    settings.ARCA_PROCESSOR_TIMEOUT_SECONDS = 0

    with pytest.raises(RuntimeError, match="ARCA_PROCESSOR_TIMEOUT_SECONDS"):
        settings.validate_for_startup()


def test_startup_rejects_a_non_http_arca_url():
    settings = Settings()
    settings.ENVIRONMENT = "dev"
    settings.ARCA_PROCESSOR_URL = "file:///etc/passwd"

    with pytest.raises(RuntimeError, match="ARCA_PROCESSOR_URL"):
        settings.validate_for_startup()
