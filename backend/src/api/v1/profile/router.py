from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.dependencies import get_current_user
from api.v1.profile.schemas import ProfileResponse, ProfileUpdate
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User
from domain.profile import ProfileValidationError, UserProfile
from domain.repositories import UserRepository
from domain.use_cases import GetUserProfile, UpdateUserProfile, UserNotFoundError

router = APIRouter(prefix="/profile", tags=["profile"])


def get_user_repository(db: AsyncSession = Depends(get_db)) -> UserRepository:
    return SQLUserRepository(db)


def _response(profile: UserProfile) -> ProfileResponse:
    return ProfileResponse(
        first_name=profile.first_name,
        last_name=profile.last_name,
        birthdate=profile.birthdate,
        phone=profile.phone,
        onboarding_complete=profile.onboarding_complete,
        order_status_emails=profile.order_status_emails,
    )


@router.get("", response_model=ProfileResponse)
async def get_profile(
    user_repo: UserRepository = Depends(get_user_repository),
    current_user: User = Depends(get_current_user),
):
    try:
        profile = await GetUserProfile(user_repo).execute(current_user.id)
    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario inexistente",
        ) from exc
    return _response(profile)


@router.patch("", response_model=ProfileResponse)
async def update_profile(
    payload: ProfileUpdate,
    user_repo: UserRepository = Depends(get_user_repository),
    current_user: User = Depends(get_current_user),
):
    try:
        profile = await UpdateUserProfile(user_repo).execute(
            current_user.id, **payload.model_dump(exclude_unset=True)
        )
    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario inexistente",
        ) from exc
    except ProfileValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        ) from e
    return _response(profile)
