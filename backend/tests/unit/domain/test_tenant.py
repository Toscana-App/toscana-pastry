import pytest

from domain.models import Tenant
from domain.use_cases.create_tenant import CreateTenant, TenantAlreadyExistsError
from domain.use_cases.get_tenant_by_user import GetTenantByUser
from domain.use_cases.update_tenant import TenantNotFoundError, UpdateTenant


class FakeTenantRepository:
    def __init__(self):
        self.items: dict[str, Tenant] = {}

    async def get_by_user_id(self, user_id: str):
        return next((t for t in self.items.values() if t.user_id == user_id), None)

    async def save(self, tenant: Tenant) -> Tenant:
        self.items[tenant.user_id] = tenant
        return tenant


def test_tenant_defaults_to_ars():
    tenant = Tenant(user_id="u1", name="Repostería La Flor")
    assert tenant.currency == "ARS"
    assert tenant.city is None
    assert tenant.id


def test_tenant_name_required():
    with pytest.raises(ValueError):
        Tenant(user_id="u1", name="")


def test_tenant_name_max_120():
    with pytest.raises(ValueError):
        Tenant(user_id="u1", name="x" * 121)


def test_tenant_name_120_ok():
    tenant = Tenant(user_id="u1", name="x" * 120)
    assert len(tenant.name) == 120


def test_tenant_currency_must_be_supported():
    with pytest.raises(ValueError):
        Tenant(user_id="u1", name="X", currency="BRL")


def test_tenant_city_optional_max_120():
    assert Tenant(user_id="u1", name="X").city is None
    with pytest.raises(ValueError):
        Tenant(user_id="u1", name="X", city="x" * 121)


async def test_create_tenant_persists_with_defaults():
    repo = FakeTenantRepository()
    tenant = await CreateTenant(repo).execute("u1", "Repostería La Flor")
    stored = await repo.get_by_user_id("u1")
    assert stored is not None
    assert stored is tenant
    assert stored.currency == "ARS"
    assert stored.city is None


async def test_create_tenant_rejects_duplicate():
    repo = FakeTenantRepository()
    await CreateTenant(repo).execute("u1", "Uno")
    with pytest.raises(TenantAlreadyExistsError):
        await CreateTenant(repo).execute("u1", "Otro")


async def test_create_tenant_invalid_name_raises():
    repo = FakeTenantRepository()
    with pytest.raises(ValueError):
        await CreateTenant(repo).execute("u1", "")


async def test_update_tenant_partial_keeps_name():
    repo = FakeTenantRepository()
    created = await CreateTenant(repo).execute("u1", "Repostería La Flor")
    updated = await UpdateTenant(repo).execute("u1", city="Río Tercero")
    assert updated.name == created.name
    assert updated.city == "Río Tercero"
    stored = await repo.get_by_user_id("u1")
    assert stored is not None
    assert stored.city == "Río Tercero"
    assert stored.name == "Repostería La Flor"


async def test_update_tenant_requires_existing():
    repo = FakeTenantRepository()
    with pytest.raises(TenantNotFoundError):
        await UpdateTenant(repo).execute("u1", city="X")


async def test_update_tenant_explicit_null_city_clears():
    repo = FakeTenantRepository()
    await CreateTenant(repo).execute("u1", "Repostería La Flor", city="Río Tercero")
    updated = await UpdateTenant(repo).execute("u1", city=None)
    assert updated.city is None
    stored = await repo.get_by_user_id("u1")
    assert stored is not None
    assert stored.city is None


async def test_update_tenant_omitted_city_keeps():
    repo = FakeTenantRepository()
    await CreateTenant(repo).execute("u1", "Repostería La Flor", city="Río Tercero")
    updated = await UpdateTenant(repo).execute("u1", name="Otro nombre")
    assert updated.city == "Río Tercero"
    assert updated.name == "Otro nombre"


async def test_update_tenant_validates():
    repo = FakeTenantRepository()
    await CreateTenant(repo).execute("u1", "Uno")
    with pytest.raises(ValueError):
        await UpdateTenant(repo).execute("u1", name="")


async def test_get_tenant_by_user_returns_none_when_missing():
    repo = FakeTenantRepository()
    assert await GetTenantByUser(repo).execute("u1") is None


async def test_get_tenant_by_user_returns_tenant():
    repo = FakeTenantRepository()
    created = await CreateTenant(repo).execute("u1", "Uno")
    assert await GetTenantByUser(repo).execute("u1") == created
