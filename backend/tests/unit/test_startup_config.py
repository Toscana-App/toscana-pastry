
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
                IMAGE_STORAGE="gcs",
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


# --- US-IMG-04 T3: IMAGE_STORAGE=s3 (Garage) ----------------------------------

_S3_VARS = {
    "S3_ENDPOINT_URL": "http://garage.internal:3900",
    "S3_REGION": "garage",
    "S3_BUCKET": "fotos.tienda.example.com",
    "S3_ACCESS_KEY_ID": "GKexample",
    "S3_SECRET_ACCESS_KEY": "secret-example",
}


def _s3_settings(**kw) -> Settings:
    return _settings(IMAGE_STORAGE="s3", **{**_S3_VARS, **kw})


def test_s3_settings_default_to_empty_and_path_style(monkeypatch):
    for name in [*_S3_VARS, "S3_ADDRESSING_STYLE"]:
        monkeypatch.delenv(name, raising=False)
    import importlib

    import core.config as cfg

    reloaded = importlib.reload(cfg)
    try:
        for name in _S3_VARS:
            assert getattr(reloaded.Settings, name) == "", name
        # Garage always supports path-style; there is no default region.
        assert reloaded.Settings.S3_ADDRESSING_STYLE == "path"
    finally:
        importlib.reload(cfg)


@pytest.mark.parametrize("environment", ["dev", "prod"])
def test_s3_with_every_variable_starts(environment):
    validate_startup(_s3_settings(ENVIRONMENT=environment))


@pytest.mark.parametrize("environment", ["dev", "prod"])
@pytest.mark.parametrize("missing", list(_S3_VARS))
def test_s3_missing_variable_fails_naming_it(environment, missing):
    with pytest.raises(RuntimeError, match=missing):
        validate_startup(_s3_settings(ENVIRONMENT=environment, **{missing: ""}))


def test_s3_failure_lists_every_missing_variable():
    with pytest.raises(RuntimeError) as error:
        validate_startup(_s3_settings(S3_REGION="", S3_BUCKET=""))
    assert "S3_REGION" in str(error.value) and "S3_BUCKET" in str(error.value)


def test_s3_secret_never_appears_in_the_error():
    with pytest.raises(RuntimeError) as error:
        validate_startup(_s3_settings(S3_BUCKET=""))
    assert _S3_VARS["S3_SECRET_ACCESS_KEY"] not in str(error.value)
    assert _S3_VARS["S3_ACCESS_KEY_ID"] not in str(error.value)


@pytest.mark.parametrize("style", ["path", "virtual"])
def test_s3_addressing_style_accepts_path_and_virtual(style):
    validate_startup(_s3_settings(S3_ADDRESSING_STYLE=style))


def test_s3_unknown_addressing_style_fails_naming_it():
    with pytest.raises(RuntimeError, match="S3_ADDRESSING_STYLE"):
        validate_startup(_s3_settings(S3_ADDRESSING_STYLE="auto"))


@pytest.mark.parametrize("endpoint", ["garage.internal:3900", "ftp://garage", "https://"])
def test_s3_endpoint_must_be_an_http_url(endpoint):
    with pytest.raises(RuntimeError, match="S3_ENDPOINT_URL"):
        validate_startup(_s3_settings(S3_ENDPOINT_URL=endpoint))


def test_prod_s3_still_requires_https_media_base_url():
    with pytest.raises(RuntimeError, match="MEDIA_PUBLIC_BASE_URL"):
        validate_startup(
            _s3_settings(ENVIRONMENT="prod", MEDIA_PUBLIC_BASE_URL="http://fotos.example.com")
        )


def test_local_storage_ignores_s3_variables():
    validate_startup(_settings(ENVIRONMENT="prod", IMAGE_STORAGE="local", S3_BUCKET=""))
