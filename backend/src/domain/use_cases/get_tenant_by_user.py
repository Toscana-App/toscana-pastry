from domain.models import Tenant
from domain.repositories import TenantRepository


class GetTenantByUser:

    def __init__(self, repository: TenantRepository):
        self._repository = repository

    async def execute(self, user_id: str) -> Tenant | None:
        return await self._repository.get_by_user_id(user_id)