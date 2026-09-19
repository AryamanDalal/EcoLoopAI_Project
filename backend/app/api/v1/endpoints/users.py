"""Self-service account endpoints: register, verify email, accept invite, profile.

Login lives in ``app.api.v1.endpoints.auth``; this module never issues tokens.
Success-path log lines record user ids, not email addresses, to keep PII out
of server logs.
"""

from logging import getLogger
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user_id
from app.api.v1.schemas.user_schemas import (
    AcceptInviteRequest,
    MessageResponse,
    RegisterRequest,
    UpdateProfileRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.db.database import get_db
from app.services.user_service import UserService

logger = getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


def _get_user_service(db: AsyncSession = Depends(get_db)) -> UserService:
    return UserService(db)


@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    data: RegisterRequest,
    service: UserService = Depends(_get_user_service),
):
    try:
        user = await service.register(data)
        logger.info("User registered: %s", user.id)
        return user
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Registration failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed",
        ) from exc


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    data: VerifyEmailRequest,
    service: UserService = Depends(_get_user_service),
):
    try:
        await service.verify_email(data.token)
        logger.info("Email verified successfully")
        return MessageResponse(message="Email verified successfully")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Email verification failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Email verification failed",
        ) from exc


@router.post("/accept-invite", response_model=MessageResponse)
async def accept_invite(
    data: AcceptInviteRequest,
    service: UserService = Depends(_get_user_service),
):
    """Complete an admin invitation by choosing a password.

    The token is the emailed invite link's ``token`` query parameter; accepting
    it also marks the address verified, since only the mailbox owner has it.
    """
    try:
        user = await service.accept_invite(data.token, data.password)
        logger.info("Invite accepted by user %s", user.id)
        return MessageResponse(message="Invite accepted. You can now log in.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Accepting invite failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to accept invite",
        ) from exc


@router.get("/profile", response_model=UserResponse)
async def get_profile(
    user_id: UUID = Depends(get_current_user_id),
    service: UserService = Depends(_get_user_service),
):
    try:
        return await service.get_profile(user_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Failed to get profile for user %s: %s", user_id, exc, exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve profile",
        ) from exc


@router.put("/profile", response_model=UserResponse)
async def update_profile(
    data: UpdateProfileRequest,
    user_id: UUID = Depends(get_current_user_id),
    service: UserService = Depends(_get_user_service),
):
    try:
        result = await service.update_profile(user_id, data)
        logger.info("Profile updated for user %s", user_id)
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Failed to update profile for user %s: %s", user_id, exc, exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update profile",
        ) from exc
