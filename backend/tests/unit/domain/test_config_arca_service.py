"""T2 — Config ARCA_SERVICE (RNF-P13-03 / RNF-P13-05, decisión D4).

Sin config ARCA_SERVICE el arranque no degrada a crash: la degradación es un
503 al llamar. En ``ENVIRONMENT=prod`` ``validate_startup`` exige
``ARCA_SERVICE_URL`` y ``ARCA_SERVICE_TOKEN`` (reemplaza el requisito de
credenciales ARCA locales).
"""

import importlib

import pytest

import core.config as cfg
from core.config import (
    Settings,
    validate_startup,
)


def _settings(**overrides) -> Settings:
    s = Settings()
    s.ENVIRONMENT = "dev"
    s.SECRET_KEY = "a-real-secret-of-at-least-32-bytes"
    s.REFRESH_SECRET_KEY = "a-real-refresh-secret-of-32-bytes!"
    s.DATABASE_URL = "postgresql+asyncpg://toscana_app@db.internal:5432/toscana_db"
    s.FORWARDED_ALLOW_IPS = "127.0.0.1"
    s.MP_WEBHOOK_SECRET = "whsec"
    s.AFIP_ENV = "homo"
    s.AFIP_PRIVATE_KEY_PATH = ""
    s.AFIP_CERT_PATH = ""
    s.AFIP_PRIVATE_KEY_PEM = ""
    s.AFIP_CERT_PEM = ""
    s.AFIP_WSAA_URL = ""
    s.AFIP_WSFE_URL = ""
    s.ARCA_SERVICE_URL = None
    s.ARCA_SERVICE_TOKEN = None
    s.CORS_ORIGINS = ["https://toscana.app"]
    s.MEDIA_PUBLIC_BASE_URL = "https://img.example.com/media"
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


def test_arca_service_defaults_to_none(monkeypatch):
    monkeypatch.delenv("ARCA_SERVICE_URL", raising=False)
    monkeypatch.delenv("ARCA_SERVICE_TOKEN", raising=False)
    reloaded = importlib.reload(cfg)
    assert reloaded.Settings.ARCA_SERVICE_URL is None
    assert reloaded.Settings.ARCA_SERVICE_TOKEN is None


def test_prod_requires_arca_service_url():
    with pytest.raises(RuntimeError, match="ARCA_SERVICE_URL"):
        validate_startup(
            _settings(
                ENVIRONMENT="prod",
                AFIP_ENV="prod",
                ARCA_SERVICE_TOKEN="service-token",
            )
        )


def test_prod_requires_arca_service_token():
    with pytest.raises(RuntimeError, match="ARCA_SERVICE_TOKEN"):
        validate_startup(
            _settings(
                ENVIRONMENT="prod",
                AFIP_ENV="prod",
                ARCA_SERVICE_URL="http://arca-service.internal:8120",
            )
        )


def test_prod_with_arca_service_config_starts():
    validate_startup(
        _settings(
            ENVIRONMENT="prod",
            AFIP_ENV="prod",
            ARCA_SERVICE_URL="http://arca-service.internal:8120",
            ARCA_SERVICE_TOKEN="***",
        )
    )


def test_dev_without_arca_service_config_starts():
    validate_startup(_settings())
