from domain.models import Tenant
from domain.repositories import TenantRepository


class TenantAlreadyExistsError(Exception):
    pass


class CreateTenant:

    def __init__(self, repository: TenantRepository):
        self._repository = repository

    async def execute(
        self, user_id: str, name: str, currency: str = "ARS", city: str | None = None
    ) -> Tenant:
        existing = await self._repository.get_by_user_id(user_id)
        if existing is not None:
            raise TenantAlreadyExistsError(f"El usuario {user_id} ya tiene un tenant")
        tenant = Tenant(user_id=user_id, name=name, currency=currency, city=city)
        return await self._repository.save(tenant)