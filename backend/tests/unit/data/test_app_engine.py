from core.config import Settings
from data.db import build_app_engine

APP_URL = "postgresql+asyncpg://toscana_app@db.internal:5432/toscana_db"


def _settings(**kw) -> Settings:
    s = Settings()
    s.DATABASE_URL = APP_URL
    s.DB_ECHO = False
    for k, v in kw.items():
        setattr(s, k, v)
    return s


async def test_app_engine_does_not_echo_sql_by_default():
    engine = build_app_engine(_settings())
    try:
        assert engine.echo is False
    finally:
        await engine.dispose()


async def test_app_engine_echoes_sql_when_db_echo_is_on():
    engine = build_app_engine(_settings(DB_ECHO=True))
    try:
        assert engine.echo is True
    finally:
        await engine.dispose()


async def test_app_engine_uses_the_configured_database_url():
    engine = build_app_engine(_settings())
    try:
        assert engine.url.render_as_string(hide_password=False) == APP_URL
    finally:
        await engine.dispose()
