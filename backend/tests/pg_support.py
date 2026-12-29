import os

from sqlalchemy.engine import URL as DatabaseURL
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from data.db import build_engine

# Roles and fixed-name databases belong to the whole Postgres cluster. Tests that
# create or alter them share this xdist group, so a single worker runs them all.
CLUSTER_GROUP = "postgres_cluster"


def worker_url(url: DatabaseURL, worker: str | None) -> DatabaseURL:
    """Tests truncate every table, so each pytest-xdist worker needs its own database."""
    assert url.database and url.database.endswith("_test"), (
        f"TEST_DATABASE_URL must target a *_test database, got {url.database!r}"
    )
    if worker is None:
        return url
    return url.set(database=f"{url.database.removesuffix('_test')}_{worker}_test")


URL = worker_url(
    make_url(
        os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+asyncpg://postgres:password@localhost:5432/toscana_test",
        )
    ),
    os.getenv("PYTEST_XDIST_WORKER"),
)
TEST_DATABASE_URL = URL.render_as_string(hide_password=False)


def make_test_engine():
    return build_engine(TEST_DATABASE_URL, poolclass=NullPool)
