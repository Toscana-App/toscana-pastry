
import pytest

from core.config import DEV_SECRET_KEY, Settings, validate_startup


def _settings(**kw) -> Settings:
    s = Settings()
    s.ENVIRONMENT = "dev"
    s.SECRET_KEY = "a-real-secret"
    s.REFRESH_SECRET_KEY = "a-real-refresh-secret"
    s.MP_WEBHOOK_SECRET = "whsec"
    s.AFIP_ENV = "prod"
    s.AFIP_PRIVATE_KEY_PATH = "/run/secrets/afip_key.pem"
    s.AFIP_CERT_PATH = "/run/secrets/afip_cert.pem"
    s.AFRELAY_URL = "http://afrelay.internal:8110"
    s.AFRELAY_JWT_SECRET = "jwt-secret"
    s.IMAGE_STORAGE = "local"
    s.MEDIA_PUBLIC_BASE_URL = "https://img.example.com/media"
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_environment_defaults_to_dev(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    import importlib

    import core.config as cfg

    assert importlib.reload(cfg).Settings.ENVIRONMENT == "dev"


def test_dev_allows_defaults():
    validate_startup(_settings(SECRET_KEY=DEV_SECRET_KEY, MP_WEBHOOK_SECRET=""))


def test_prod_refuses_dev_secret_key():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_startup(_settings(ENVIRONMENT="prod", SECRET_KEY=DEV_SECRET_KEY))


def test_prod_refuses_missing_webhook_secret():
    with pytest.raises(RuntimeError, match="MP_WEBHOOK_SECRET"):
        validate_startup(_settings(ENVIRONMENT="prod", MP_WEBHOOK_SECRET=""))


def test_prod_with_safe_config_starts():
    validate_startup(_settings(ENVIRONMENT="prod"))


# --- US-IMG-01 T3: image storage settings ---------------------------------


def test_image_storage_defaults(monkeypatch):
    monkeypatch.delenv("IMAGE_STORAGE", raising=False)
    monkeypatch.delenv("MEDIA_PUBLIC_BASE_URL", raising=False)
    import importlib

    import core.config as cfg

    reloaded = importlib.reload(cfg)
    try:
        assert reloaded.Settings.IMAGE_STORAGE == "local"
        assert reloaded.Settings.MEDIA_PUBLIC_BASE_URL == "http://localhost:8000/media"
    finally:
        importlib.reload(cfg)


def test_unknown_image_storage_fails_naming_the_variable():
    with pytest.raises(RuntimeError, match="IMAGE_STORAGE"):
        validate_startup(_settings(IMAGE_STORAGE="foo"))


def test_unknown_image_storage_fails_in_prod_too():
    with pytest.raises(RuntimeError, match="IMAGE_STORAGE"):
        validate_startup(
            _settings(
                ENVIRONMENT="prod",
                IMAGE_STORAGE="s3",
                MEDIA_PUBLIC_BASE_URL="https://img.example.com/media",
            )
        )


def test_dev_allows_default_media_base_url():
    validate_startup(_settings(MEDIA_PUBLIC_BASE_URL="http://localhost:8000/media"))


@pytest.mark.parametrize(
    "base_url",
    ["", "http://localhost:8000/media", "http://img.example.com/media", "img.example.com/media"],
)
def test_prod_requires_https_media_base_url(base_url):
    # DI9 (to confirm with Gaspar): required and https in prod, even with local storage.
    with pytest.raises(RuntimeError, match="MEDIA_PUBLIC_BASE_URL"):
        validate_startup(_settings(ENVIRONMENT="prod", MEDIA_PUBLIC_BASE_URL=base_url))


def test_prod_with_https_media_base_url_starts():
    validate_startup(
        _settings(ENVIRONMENT="prod", MEDIA_PUBLIC_BASE_URL="https://img.example.com/media")
    )
