import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi import status as http_status
from fastapi.responses import JSONResponse

from api.v1.admin.schemas import (
    AdminUserItem,
    BusinessApplicationDecisionResponse,
    BusinessApplicationListResponse,
    UserListResponse,
)
from api.v1.admin.schemas import (
    BusinessApplicationItem as BusinessApplicationItemSchema,
)
from api.v1.auth.dependencies import (
    get_business_application_repository,
    get_user_repository,
)
from api.v1.dependencies import require_admin
from api.v1.payment_methods.dependencies import get_transfer_account_repository
from api.v1.payment_methods.schemas import (
    TransferAccountAdmin,
    TransferAccountInput,
    transfer_account_schema,
)
from api.v1.rate_limit import SlidingWindowRateLimiter
from domain.bank_account import (
    StoredTransferAccount,
    TransferAccount,
    TransferAccountConflictError,
)
from domain.business_application import (
    ApplicationAlreadyDecided,
    ApplicationNotFoundError,
    BusinessApplicationRepository,
    BusinessApplicationStatus,
)
from domain.models import User
from domain.repositories import TransferAccountRepository, UserRepository
from domain.use_cases import (
    BusinessApplicationItem,
    DecideBusinessApplication,
    ListBusinessApplications,
    ListUsers,
)

router = APIRouter(prefix="/admin", tags=["admin"])

# Per admin (user key): the form saves once per click; this only caps abuse.
TRANSFER_ACCOUNT_MAX_REQUESTS = 30
TRANSFER_ACCOUNT_WINDOW_SECONDS = 60
transfer_account_limiter = SlidingWindowRateLimiter(
    max_requests=TRANSFER_ACCOUNT_MAX_REQUESTS,
    window_seconds=TRANSFER_ACCOUNT_WINDOW_SECONDS,
)


@router.get("/users", response_model=UserListResponse)
async def list_users(
    _admin: User = Depends(require_admin),
    user_repo: UserRepository = Depends(get_user_repository),
):
    users = await ListUsers(user_repo).execute()
    items = [
        AdminUserItem(
            user_id=user.id,
            email=user.email,
            role=user.role,
            google_id=user.google_id,
        )
        for user in users
    ]
    return UserListResponse(total=len(items), users=items)


def _item_schema(item: BusinessApplicationItem) -> BusinessApplicationItemSchema:
    return BusinessApplicationItemSchema(
        id=item.id,
        user_id=item.user_id,
        email=item.email,
        first_name=item.first_name,
        last_name=item.last_name,
        dni=item.dni,
        street_line_1=item.street_line_1,
        city=item.city,
        status=item.status.value,
        created_at=item.created_at,
    )


@router.get("/business-applications", response_model=BusinessApplicationListResponse)
async def list_business_applications(
    status: str = "pending",
    _admin: User = Depends(require_admin),
    application_repo: BusinessApplicationRepository = Depends(
        get_business_application_repository
    ),
    user_repo: UserRepository = Depends(get_user_repository),
):
    try:
        application_status = BusinessApplicationStatus(status)
    except ValueError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Estado inválido: {status}",
        ) from exc
    items = await ListBusinessApplications(application_repo, user_repo).execute(
        application_status
    )
    return BusinessApplicationListResponse(
        total=len(items),
        applications=[_item_schema(item) for item in items],
    )


async def _decide(
    application_id: str,
    decision: str,
    application_repo: BusinessApplicationRepository,
    user_repo: UserRepository,
) -> BusinessApplicationDecisionResponse:
    try:
        application = await DecideBusinessApplication(
            application_repo, user_repo
        ).execute(application_id, decision)
    except ApplicationNotFoundError as exc:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="La solicitud de negocio no existe.",
        ) from exc
    except ApplicationAlreadyDecided as e:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from e
    return BusinessApplicationDecisionResponse(
        id=application.id, status=application.status.value
    )


@router.post(
    "/business-applications/{application_id}/approve",
    response_model=BusinessApplicationDecisionResponse,
)
async def approve_business_application(
    application_id: str,
    _admin: User = Depends(require_admin),
    application_repo: BusinessApplicationRepository = Depends(
        get_business_application_repository
    ),
    user_repo: UserRepository = Depends(get_user_repository),
):
    return await _decide(application_id, "approve", application_repo, user_repo)


@router.post(
    "/business-applications/{application_id}/reject",
    response_model=BusinessApplicationDecisionResponse,
)
async def reject_business_application(
    application_id: str,
    _admin: User = Depends(require_admin),
    application_repo: BusinessApplicationRepository = Depends(
        get_business_application_repository
    ),
    user_repo: UserRepository = Depends(get_user_repository),
):
    return await _decide(application_id, "reject", application_repo, user_repo)


def _transfer_account_admin(stored: StoredTransferAccount) -> TransferAccountAdmin:
    return TransferAccountAdmin(
        **transfer_account_schema(stored.account).model_dump(),
        updated_at=stored.updated_at,
        updated_by=stored.updated_by_email,
        version=stored.version,
    )


@router.get(
    "/transfer-account",
    response_model=TransferAccountAdmin | None,
    dependencies=[Depends(transfer_account_limiter.dependency())],
)
async def get_transfer_account(
    _admin: User = Depends(require_admin),
    repo: TransferAccountRepository = Depends(get_transfer_account_repository),
) -> TransferAccountAdmin | None:
    stored = await repo.get()
    return _transfer_account_admin(stored) if stored is not None else None


@router.put(
    "/transfer-account",
    response_model=TransferAccountAdmin,
    dependencies=[Depends(transfer_account_limiter.dependency())],
)
async def put_transfer_account(
    payload: TransferAccountInput,
    admin: User = Depends(require_admin),
    repo: TransferAccountRepository = Depends(get_transfer_account_repository),
) -> TransferAccountAdmin | JSONResponse:
    # The schema already validated each field with the same domain rules.
    account = TransferAccount.create(**payload.model_dump(exclude={"version"}))
    try:
        stored = await repo.save(
            account,
            user_id=admin.id,
            user_email=admin.email,
            now=datetime.datetime.now(datetime.UTC),
            expected_version=payload.version,
        )
    except TransferAccountConflictError:
        # The frontend branches on the code to offer a reload.
        return JSONResponse(
            status_code=http_status.HTTP_409_CONFLICT,
            content={
                "code": "transfer_account_changed",
                "detail": "Otra persona cambió los datos mientras los editabas. "
                "Recargá la página y revisalos.",
            },
        )
    return _transfer_account_admin(stored)
