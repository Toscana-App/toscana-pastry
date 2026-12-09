import pytest
from sqlalchemy.exc import IntegrityError

from data.repositories.sql_tenant_repository import SQLTenantRepository
from domain.models import Tenant
from domain.use_cases.create_tenant import TenantAlreadyExistsError


class _EmptyScalars:
    def first(self):
        return None


class _EmptyResult:
    def scalars(self):
        return _EmptyScalars()


class _RacingSession:
    """Simula la carrera de check-then-insert: el select no ve la fila,
    pero el commit choca contra el unique de user_id (un insert
    concurrente se commiteo entre el check y el commit)."""

    def __init__(self):
        self.rollback_calls = 0

    def add(self, orm):
        pass

    async def execute(self, stmt):
        return _EmptyResult()

    async def commit(self):
        raise IntegrityError(
            "INSERT INTO tenants ...",
            {},
            RuntimeError("duplicate key value violates unique constraint"),
        )

    async def rollback(self):
        self.rollback_calls += 1


async def test_save_concurrent_insert_maps_to_tenant_already_exists():
    session = _RacingSession()
    repo = SQLTenantRepository(session)
    with pytest.raises(TenantAlreadyExistsError):
        await repo.save(Tenant(user_id="u1", name="Uno"))
    assert session.rollback_calls == 1
