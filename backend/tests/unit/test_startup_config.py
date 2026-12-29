import importlib
from collections.abc import Callable, Iterator

import pytest

import core.config as cfg
from core.config import DEV_SECRET_KEY, MIN_SECRET_BYTES, Settings, validate_startup

STRONG_SECRET = "s" * MIN_SECRET_BYTES
STRONG_REFRESH_SECRET = "r" * MIN_SECRET_BYTES
PROD_ORIGIN = "https://toscana.app"


def _settings(**kw) -> Settings:
    s = Settings()
    s.ENVIRONMENT = "dev"
    s.SECRET_KEY = STRONG_SECRET
    s.REFRESH_SECRET_KEY = STRONG_REFRESH_SECRET
    s.DATABASE_URL = "postgresql+asyncpg://toscana_app@db.internal:5432/toscana_db"
    s.FORWARDED_ALLOW_IPS = "127.0.0.1"
    s.MP_WEBHOOK_SECRET = "whsec"
    s.AFIP_ENV = "prod"
    s.AFIP_PRIVATE_KEY_PATH = "/run/secrets/afip_key.pem"
    s.AFIP_CERT_PATH = "/run/secrets/afip_cert.pem"
    s.ARCA_SERVICE_URL = "http://arca-service.internal:8120"
    s.ARCA_SERVICE_TOKEN = "service-token"
    s.CORS_ORIGINS = [PROD_ORIGIN]
    s.IMAGE_STORAGE = "local"
    s.MEDIA_PUBLIC_BASE_URL = "https://img.example.com/media"
    for k, v in kw.items():
        setattr(s, k, v)
    return s


@pytest.fixture
def reload_config(monkeypatch) -> Iterator[Callable[..., type[Settings]]]:
    """Re-read Settings from a patched environment, then restore the module."""

    def _reload(**env: "str | None") -> type[Settings]:
        for name, value in env.items():
            if value is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, value)
        return importlib.reload(cfg).Settings

    yield _reload
    monkeypatch.undo()
    importlib.reload(cfg)


def test_environment_defaults_to_prod(reload_config):
    assert reload_config(ENVIRONMENT=None).ENVIRONMENT == "prod"


def test_implicit_prod_failure_explains_how_to_run_locally(reload_config):
    settings_cls = reload_config(ENVIRONMENT=None, SECRET_KEY=None, DATABASE_URL=None)

    with pytest.raises(RuntimeError, match="ENVIRONMENT=dev"):
        settings_cls().validate_for_startup()


def test_explicit_prod_failure_has_no_local_hint(reload_config):
    settings_cls = reload_config(ENVIRONMENT="prod", SECRET_KEY=None, DATABASE_URL=None)

    with pytest.raises(RuntimeError) as raised:
        settings_cls().validate_for_startup()

    assert "ENVIRONMENT=dev" not in str(raised.value)


def test_db_echo_defaults_to_false(reload_config):
    assert reload_config(DB_ECHO=None).DB_ECHO is False


def test_db_echo_reads_true_from_env(reload_config):
    assert reload_config(DB_ECHO="true").DB_ECHO is True


def test_database_url_falls_back_to_local_outside_prod(reload_config):
    settings = reload_config(DATABASE_URL=None)()
    assert settings.DATABASE_URL == ""
    assert settings.database_url.startswith("postgresql+asyncpg://")


def test_database_url_reads_env(reload_config):
    url = "postgresql+asyncpg://toscana_app@db.internal:5432/toscana_db"
    assert reload_config(DATABASE_URL=url)().database_url == url


def test_dev_allows_defaults():
    validate_startup(
        _settings(
            SECRET_KEY=DEV_SECRET_KEY,
            MP_WEBHOOK_SECRET="",
            DATABASE_URL="",
            FORWARDED_ALLOW_IPS="*",
        )
    )


def test_prod_refuses_dev_secret_key():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_startup(_settings(ENVIRONMENT="prod", SECRET_KEY=DEV_SECRET_KEY))


def test_prod_refuses_missing_webhook_secret():
    with pytest.raises(RuntimeError, match="MP_WEBHOOK_SECRET"):
        validate_startup(_settings(ENVIRONMENT="prod", MP_WEBHOOK_SECRET=""))


def test_prod_refuses_short_secret_key():
    short = "x" * (MIN_SECRET_BYTES - 1)
    with pytest.raises(RuntimeError, match="SECRET_KEY must be at least"):
        validate_startup(_settings(ENVIRONMENT="prod", SECRET_KEY=short))


def test_prod_refuses_short_refresh_secret_key():
    short = "x" * (MIN_SECRET_BYTES - 1)
    with pytest.raises(RuntimeError, match="REFRESH_SECRET_KEY must be at least"):
        validate_startup(_settings(ENVIRONMENT="prod", REFRESH_SECRET_KEY=short))


def test_secret_length_counts_bytes_not_characters():
    # 16 two-byte characters are 32 bytes.
    multibyte = "ñ" * (MIN_SECRET_BYTES // 2)
    validate_startup(_settings(ENVIRONMENT="prod", SECRET_KEY=multibyte))


def test_prod_refuses_missing_database_url():
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        validate_startup(_settings(ENVIRONMENT="prod", DATABASE_URL=""))


@pytest.mark.parametrize("value", ["*", "127.0.0.1, *"])
def test_prod_refuses_wildcard_forwarded_allow_ips(value):
    with pytest.raises(RuntimeError, match="FORWARDED_ALLOW_IPS"):
        validate_startup(_settings(ENVIRONMENT="prod", FORWARDED_ALLOW_IPS=value))


def test_prod_with_safe_config_starts():
    validate_startup(_settings(ENVIRONMENT="prod"))


def test_cors_origins_read_from_env(reload_config):
    settings = reload_config(
        CORS_ORIGINS="https://toscana.app, https://www.toscana.app"
    )()
    assert settings.CORS_ORIGINS == ["https://toscana.app", "https://www.toscana.app"]


@pytest.mark.parametrize(
    "origins",
    [
        pytest.param([], id="empty"),
        pytest.param(["*"], id="wildcard"),
        pytest.param([PROD_ORIGIN, "*"], id="wildcard-among-others"),
        pytest.param(["http://toscana.app"], id="plain-http"),
        pytest.param(["https://toscana.app/"], id="trailing-slash"),
        pytest.param(["https://toscana.app/app"], id="with-path"),
        pytest.param(["https://toscana.app?x=1"], id="with-query"),
        pytest.param(["https://user@toscana.app"], id="with-userinfo"),
        pytest.param(["https://Toscana.app"], id="not-lowercase"),
        pytest.param(["toscana.app"], id="no-scheme"),
        pytest.param(["https://"], id="no-host"),
        pytest.param(["https://toscana.app:99999"], id="bad-port"),
    ],
)
def test_prod_refuses_unsafe_cors_origins(origins):
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_startup(_settings(ENVIRONMENT="prod", CORS_ORIGINS=origins))


@pytest.mark.parametrize(
    "origins",
    [
        pytest.param([PROD_ORIGIN], id="single"),
        pytest.param([PROD_ORIGIN, "https://www.toscana.app"], id="two"),
        pytest.param(["https://toscana.app:8443"], id="with-port"),
    ],
)
def test_prod_accepts_exact_https_origins(origins):
    validate_startup(_settings(ENVIRONMENT="prod", CORS_ORIGINS=origins))


def test_dev_refuses_wildcard_cors_origin():
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_startup(_settings(CORS_ORIGINS=["http://localhost:3000", "*"]))


def test_dev_accepts_local_http_origins():
    validate_startup(
        _settings(CORS_ORIGINS=["http://localhost:3000", "http://127.0.0.1:3000"])
    )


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
    [
        "",
        "http://localhost:8000/media",
        "http://img.example.com/media",
        "img.example.com/media",
    ],
)
def test_prod_requires_https_media_base_url(base_url):
    # DI9 (to confirm with Gaspar): required and https in prod, even with local storage.
    with pytest.raises(RuntimeError, match="MEDIA_PUBLIC_BASE_URL"):
        validate_startup(_settings(ENVIRONMENT="prod", MEDIA_PUBLIC_BASE_URL=base_url))


def test_prod_with_https_media_base_url_starts():
    validate_startup(
        _settings(
            ENVIRONMENT="prod", MEDIA_PUBLIC_BASE_URL="https://img.example.com/media"
        )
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


@pytest.mark.parametrize(
    "endpoint", ["garage.internal:3900", "ftp://garage", "https://"]
)
def test_s3_endpoint_must_be_an_http_url(endpoint):
    with pytest.raises(RuntimeError, match="S3_ENDPOINT_URL"):
        validate_startup(_s3_settings(S3_ENDPOINT_URL=endpoint))


def test_prod_s3_still_requires_https_media_base_url():
    with pytest.raises(RuntimeError, match="MEDIA_PUBLIC_BASE_URL"):
        validate_startup(
            _s3_settings(
                ENVIRONMENT="prod", MEDIA_PUBLIC_BASE_URL="http://fotos.example.com"
            )
        )


def test_local_storage_ignores_s3_variables():
    validate_startup(_settings(ENVIRONMENT="prod", IMAGE_STORAGE="local", S3_BUCKET=""))
