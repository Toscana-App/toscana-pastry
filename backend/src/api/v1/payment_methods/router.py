"""Payment methods offered at checkout (US-TRA-01, S5)."""

from fastapi import APIRouter, Depends

from api.v1.dependencies import get_current_user
from api.v1.payment_methods.dependencies import get_transfer_account_repository
from api.v1.payment_methods.schemas import (
    PaymentMethodName,
    PaymentMethodsResponse,
    transfer_account_schema,
)
from domain.models import User
from domain.repositories import TransferAccountRepository

router = APIRouter(tags=["payment-methods"])

# Order of the checkout options; transfer only when the admin loaded an account.
_ALWAYS_AVAILABLE: tuple[PaymentMethodName, ...] = ("mercadopago", "cash")


@router.get("/payment-methods", response_model=PaymentMethodsResponse)
async def list_payment_methods(
    _user: User = Depends(get_current_user),
    repo: TransferAccountRepository = Depends(get_transfer_account_repository),
) -> PaymentMethodsResponse:
    stored = await repo.get()
    if stored is None:
        return PaymentMethodsResponse(methods=list(_ALWAYS_AVAILABLE))
    return PaymentMethodsResponse(
        methods=[*_ALWAYS_AVAILABLE, "transfer"],
        transfer_account=transfer_account_schema(stored.account),
    )
