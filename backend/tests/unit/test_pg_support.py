from sqlalchemy.engine import make_url

from pg_support import worker_url

BASE = make_url("postgresql+asyncpg://u:p@localhost:5432/toscana_test")


def test_a_run_without_workers_uses_the_configured_database():
    assert worker_url(BASE, None).database == "toscana_test"


def test_each_worker_gets_its_own_test_database():
    databases = {worker_url(BASE, w).database for w in ("gw0", "gw1")}

    assert databases == {"toscana_gw0_test", "toscana_gw1_test"}
