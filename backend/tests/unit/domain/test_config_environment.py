import pytest

from core.config import DEFAULT_DEV_SECRET_KEY, Settings


def _settings(env: str, key: str, mp: str = "") -> Settings:
    s = Settings()
    s.MP_WEBHOOK_SECRET = mp
    s.ENVIRONMENT = env
    s.SECRET_KEY = key
    s.REFRESH_SECRET_KEY = "a-real-refresh-secret-of-32-bytes!"
    s.DATABASE_URL = "postgresql+asyncpg://toscana_app@db.internal:5432/toscana_db"
    s.FORWARDED_ALLOW_IPS = "127.0.0.1"
    s.AFIP_ENV = "prod"
    s.AFIP_PRIVATE_KEY_PATH = "/run/secrets/afip_key.pem"
    s.AFIP_CERT_PATH = "/run/secrets/afip_cert.pem"
    s.ARCA_SERVICE_URL = "http://arca-service.internal:8120"
    s.ARCA_SERVICE_TOKEN = "service-token"
    s.CORS_ORIGINS = ["https://toscana.app"]
    s.MEDIA_PUBLIC_BASE_URL = "https://img.example.com/media"
    return s


def test_dev_allows_default_secret():
    _settings("dev", DEFAULT_DEV_SECRET_KEY).validate_for_startup()


def test_prod_with_default_secret_refuses_to_start():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _settings("prod", DEFAULT_DEV_SECRET_KEY).validate_for_startup()


def test_prod_with_custom_secret_starts():
    _settings(
        "prod", "a-real-secret-of-at-least-32-bytes", mp="whsec"
    ).validate_for_startup()
