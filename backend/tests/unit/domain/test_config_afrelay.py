"""T3 — Config AFRELAY (RNF-P13-03 / RNF-P13-05, decisión D4).

Sin config AFRELAY el arranque no degrada a crash: la degradación es un 503
al llamar. En ``ENVIRONMENT=prod`` ``validate_startup`` exige ``AFRELAY_URL``
y ``AFRELAY_JWT_SECRET`` (reemplaza el requisito de credenciales ARCA locales).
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
    s.AFRELAY_URL = None
    s.AFRELAY_JWT_SECRET = None
    s.CORS_ORIGINS = ["https://toscana.app"]
    s.MEDIA_PUBLIC_BASE_URL = "https://img.example.com/media"
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


def test_afrelay_defaults_to_none(monkeypatch):
    monkeypatch.delenv("AFRELAY_URL", raising=False)
    monkeypatch.delenv("AFRELAY_JWT_SECRET", raising=False)
    reloaded = importlib.reload(cfg)
    assert reloaded.Settings.AFRELAY_URL is None
    assert reloaded.Settings.AFRELAY_JWT_SECRET is None


def test_prod_requires_afrelay_url():
    with pytest.raises(RuntimeError, match="AFRELAY_URL"):
        validate_startup(
            _settings(
                ENVIRONMENT="prod",
                AFIP_ENV="prod",
                AFRELAY_JWT_SECRET="jwt-secret",
            )
        )


def test_prod_requires_afrelay_jwt_secret():
    with pytest.raises(RuntimeError, match="AFRELAY_JWT_SECRET"):
        validate_startup(
            _settings(
                ENVIRONMENT="prod",
                AFIP_ENV="prod",
                AFRELAY_URL="http://afrelay.internal:8110",
            )
        )


def test_prod_with_afrelay_config_starts():
    validate_startup(
        _settings(
            ENVIRONMENT="prod",
            AFIP_ENV="prod",
            AFRELAY_URL="http://afrelay.internal:8110",
            AFRELAY_JWT_SECRET="***",
        )
    )


def test_dev_without_afrelay_config_starts():
    validate_startup(_settings())