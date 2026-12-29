from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.auth.dependencies import (
    get_business_application_repository,
    get_user_repository,
)
from api.v1.business_applications.schemas import (
    BusinessApplicationCreate,
    BusinessApplicationResponse,
)
from api.v1.dependencies import get_current_user
from api.v1.orders.dependencies import get_order_repository
from api.v1.tenant.router import get_tenant_repository
from domain.business_application import (
    ApplicationNotAllowed,
    ApplicationNotFoundError,
    BusinessApplication,
    BusinessApplicationRepository,
)
from domain.models import User
from domain.repositories import OrderRepository, TenantRepository, UserRepository
from domain.use_cases import ApplyForBusiness, GetMyBusinessApplication

router = APIRouter(prefix="/business-applications", tags=["business-applications"])


def _response(app: BusinessApplication) -> BusinessApplicationResponse:
    return BusinessApplicationResponse(
        id=app.id,
        user_id=app.user_id,
        status=app.status.value,
        first_name=app.first_name,
        last_name=app.last_name,
        dni=app.dni,
        street_line_1=app.street_line_1,
        city=app.city,
        created_at=app.created_at,
        decided_at=app.decided_at,
    )


@router.post(
    "",
    response_model=BusinessApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def apply_for_business(
    payload: BusinessApplicationCreate,
    current_user: User = Depends(get_current_user),
    application_repo: BusinessApplicationRepository = Depends(
        get_business_application_repository
    ),
    user_repo: UserRepository = Depends(get_user_repository),
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    order_repo: OrderRepository = Depends(get_order_repository),
):
    try:
        application = await ApplyForBusiness(
            application_repo, user_repo, tenant_repo, order_repo
        ).execute(
            current_user.id,
            payload.first_name,
            payload.last_name,
            payload.dni,
            payload.street_line_1,
            payload.city,
        )
    except ApplicationNotAllowed as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from e
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        ) from e
    return _response(application)


@router.get("/mine", response_model=BusinessApplicationResponse)
async def get_my_business_application(
    current_user: User = Depends(get_current_user),
    application_repo: BusinessApplicationRepository = Depends(
        get_business_application_repository
    ),
):
    try:
        application = await GetMyBusinessApplication(application_repo).execute(
            current_user.id
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No tenés una solicitud de negocio.",
        ) from exc
    return _response(application)
