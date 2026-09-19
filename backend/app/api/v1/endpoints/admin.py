"""Admin-only user management: list, approve and invite accounts.

Every route depends on ``require_admin``, which checks the caller's current
database role rather than the JWT claim. Invited users receive an email link to
the frontend ``/accept-invite`` page, where they choose a password via
``POST /users/accept-invite``.
"""

from logging import getLogger
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_admin
from app.api.v1.schemas.user_schemas import (
    AdminApproveRequest,
    AdminInviteRequest,
    UserListResponse,
    UserResponse,
)
from app.db.database import get_db
from app.services.user_service import UserService

logger = getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


def _get_user_service(db: AsyncSession = Depends(get_db)) -> UserService:
    return UserService(db)


@router.get("/users", response_model=UserListResponse)
async def list_users(
    _admin_id: UUID = Depends(require_admin),
    service: UserService = Depends(_get_user_service),
):
    try:
        users = await service.list_users()
        logger.info("Admin listed %d users", len(users))
        return UserListResponse(
            users=[UserResponse.model_validate(u) for u in users],
            total=len(users),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to list users: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list users",
        ) from exc


@router.post("/users/approve", response_model=UserResponse)
async def approve_user(
    data: AdminApproveRequest,
    _admin_id: UUID = Depends(require_admin),
    service: UserService = Depends(_get_user_service),
):
    try:
        result = await service.approve_user(data.user_id)
        logger.info("Admin approved user %s", data.user_id)
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to approve user %s: %s", data.user_id, exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to approve user",
        ) from exc


@router.post(
    "/users/invite", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
async def invite_user(
    data: AdminInviteRequest,
    _admin_id: UUID = Depends(require_admin),
    service: UserService = Depends(_get_user_service),
):
    """Create a pre-approved account and email the invitee a set-password link."""
    try:
        result = await service.invite_user(data.email, data.role)
        logger.info("Admin invited user %s with role %s", result.id, data.role)
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to invite user: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to invite user",
        ) from exc
