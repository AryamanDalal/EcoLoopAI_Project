"""Login and session endpoints.

``POST /auth/login`` verifies credentials through ``UserService`` and mints the
JWT that every protected route expects as ``Authorization: Bearer <token>``;
``GET /auth/me`` decodes that token back into a session. Log lines use user ids
rather than email addresses so server logs do not accumulate PII.
"""

from datetime import timedelta
from logging import getLogger

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_session
from app.api.v1.schemas.auth_schemas import (
    LoginRequest,
    LoginResponse,
    SessionResponse,
)
from app.core.security import create_access_token
from app.core.settings import settings
from app.db.database import get_db
from app.services.user_service import UserService

logger = getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def _get_user_service(db: AsyncSession = Depends(get_db)) -> UserService:
    return UserService(db)


def _build_login_response(session: SessionResponse) -> LoginResponse:
    expires = timedelta(minutes=settings.access_token_expire_minutes)
    token = create_access_token(
        {
            "sub": str(session.user_id),
            "email": str(session.email),
            "role": session.role,
            "auth_source": session.auth_source,
        },
        expires,
    )
    return LoginResponse(access_token=token, **session.model_dump())


@router.post("/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    service: UserService = Depends(_get_user_service),
) -> LoginResponse:
    try:
        session = await service.authenticate_session(request.email, request.password)
    except HTTPException as exc:
        if exc.status_code in {
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        }:
            logger.warning("Login rejected: %s", exc.detail)
            raise exc
        logger.error("Unexpected login error: %s", exc.detail, exc_info=True)
        raise
    except Exception as exc:
        logger.error("Login failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed",
        ) from exc

    logger.info("User logged in: %s", session.user_id)
    return _build_login_response(session)


@router.get("/me", response_model=SessionResponse)
async def get_me(
    session: SessionResponse = Depends(get_current_session),
) -> SessionResponse:
    return session
