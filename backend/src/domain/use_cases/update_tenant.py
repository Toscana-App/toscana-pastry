from domain.models import Tenant
from domain.repositories import TenantRepository


class TenantNotFoundError(Exception):
    pass


class _Unset:
    """Sentinel para updates parciales: distingue "campo no pasado" de
    `None` explicito (que en `city` significa limpiar el valor)."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self):
        return "<unset>"


UNSET = _Unset()


class UpdateTenant:

    def __init__(self, repository: TenantRepository):
        self._repository = repository

    async def execute(
        self,
        user_id: str,
        name: str | None = None,
        currency: str | None = None,
        city: str | None | _Unset = UNSET,
    ) -> Tenant:
        existing = await self._repository.get_by_user_id(user_id)
        if existing is None:
            raise TenantNotFoundError(f"El usuario {user_id} no tiene tenant")
        tenant = Tenant(
            id=existing.id,
            user_id=existing.user_id,
            name=name if name is not None else existing.name,
            currency=currency if currency is not None else existing.currency,
            city=existing.city if isinstance(city, _Unset) else city,
        )
        return await self._repository.save(tenant)
