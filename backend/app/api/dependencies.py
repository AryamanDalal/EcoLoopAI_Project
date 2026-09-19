"""FastAPI dependencies shared by the v1 endpoints.

Provides service factories (images, ratings, CLIP) and the authentication
dependencies that turn a ``Bearer`` JWT into a session or user id. The CLIP
service is imported lazily because ``app.services.clip_service`` pulls in torch
and transformers, which the API layer should not load at import time.
"""

from fastapi import Depends, Header, HTTPException, status
from logging import getLogger
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from pydantic import UUID4, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from supabase import Client

from app.api.v1.schemas.auth_schemas import SessionResponse
from app.core.security import decode_access_token
from app.core.settings import settings
from app.db.database import get_db
from app.db.models import AuthUser
from app.db.session import supabase
from app.db.supabase import SupabaseImagesRepository, SupabaseRatingsRepository
from app.services.images_service import ImagesService
from app.services.ratings_service import RatingsService

if TYPE_CHECKING:
    from app.services.clip_service import ClipService

logger = getLogger(__name__)


def get_supabase_client() -> Client:
    """Return the process-wide Supabase client."""
    return supabase


def get_images_service(
    supabase: Client = Depends(get_supabase_client),
) -> ImagesService:
    """Build an ImagesService backed by the Supabase images repository."""
    repository = SupabaseImagesRepository(supabase)
    return ImagesService(repository)


def get_ratings_service(
    supabase: Client = Depends(get_supabase_client),
) -> RatingsService:
    """Build a RatingsService with both the ratings and images repositories."""
    ratings_repo = SupabaseRatingsRepository(supabase)
    images_repo = SupabaseImagesRepository(supabase)
    return RatingsService(ratings_repo=ratings_repo, images_repo=images_repo)


def get_clip_service() -> "ClipService":
    """Get the singleton CLIP service instance.

    The CLIP model is loaded once on first call and reused for all requests.
    """
    from app.services.clip_service import get_clip_service_instance

    return get_clip_service_instance()


# Placeholder user used as a stand-in identity for unauthenticated requests
# ONLY when the opt-in `dev_auth_bypass_enabled` setting is explicitly turned
# on (see get_current_user_id below). This is NOT a login mechanism or
# credential of any kind — it's just a fixed UUID so that local dev requests
# without a JWT still have a consistent user_id to attach records to. It is
# never used unless that flag is set to True.
DEFAULT_USER_ID = UUID("155f77ff-b1f2-40d4-9b7d-d37884f04b8d")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise _unauthorized(
            "Missing authorization header. Please provide a valid JWT token."
        )

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise _unauthorized(
            "Invalid authorization header format. Expected: 'Bearer <token>'"
        )

    return parts[1]


def _decode_session_from_token(token: str) -> SessionResponse:
    payload = decode_access_token(token)
    if not payload:
        raise _unauthorized("Invalid or expired token. Please log in again.")

    missing_claims = [
        claim
        for claim in ("sub", "email", "role", "auth_source")
        if not payload.get(claim)
    ]
    if missing_claims:
        logger.warning("Rejecting token missing claims: %s", ", ".join(missing_claims))
        raise _unauthorized("Invalid or expired token. Please log in again.")

    try:
        return SessionResponse(
            user_id=UUID(str(payload["sub"])),
            email=payload["email"],
            role=str(payload["role"]),
            auth_source=str(payload["auth_source"]),
        )
    except (ValueError, ValidationError) as exc:
        logger.warning("Rejecting invalid session token payload: %s", exc)
        raise _unauthorized("Invalid or expired token. Please log in again.") from exc


async def get_current_session(
    authorization: Optional[str] = Header(None),
) -> SessionResponse:
    """Decode the bearer token into a full session (user id, email, role, source)."""
    token = _extract_bearer_token(authorization)
    return _decode_session_from_token(token)


async def get_current_user_id(authorization: Optional[str] = Header(None)) -> UUID4:
    """
    Get the current user ID from the local session token.

    Args:
        authorization: Authorization header with format "Bearer <jwt_token>"

    Returns:
        User UUID

    Raises:
        HTTPException: If the bearer token is invalid

    ------------------------------------------------------------------
    DEV-MODE AUTH BYPASS — READ BEFORE TOUCHING
    ------------------------------------------------------------------
    When `settings.dev_auth_bypass_enabled` is True and no Authorization
    header is sent, this returns a fixed placeholder user (DEFAULT_USER_ID)
    instead of requiring a real login. This exists purely as an opt-in
    local-development convenience, so someone running this API on their
    own machine can hit protected endpoints from curl/a browser without
    standing up the full Supabase auth flow.

    SAFE BY DEFAULT: `dev_auth_bypass_enabled` defaults to False in
    app/core/settings.py and is not set to True in any shipped config
    (.env.example, .env.test, Procfile, railway.toml, Dockerfile). It must
    be explicitly opted into via `DEV_AUTH_BYPASS_ENABLED=true` in a local
    .env file — it is independent of `settings.environment`, so simply
    running with ENVIRONMENT=development (the default) does NOT enable it.
    Never set this to true in a deployed environment.
    """

    # Opt-in dev convenience only: never active unless explicitly enabled.
    if settings.dev_auth_bypass_enabled and not authorization:
        logger.debug("Dev auth bypass enabled: using default user %s", DEFAULT_USER_ID)
        return DEFAULT_USER_ID

    session = await get_current_session(authorization)
    logger.debug("Authenticated user from local token: %s", session.user_id)
    return session.user_id


async def require_admin(
    user_id: UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> UUID:
    """Allow only users whose *current* database role is ``admin``.

    The ``role`` claim inside the JWT is deliberately not trusted here: reading
    the role from the database means demotions and deactivations take effect
    immediately rather than when the token expires.
    """
    result = await db.execute(select(AuthUser).where(AuthUser.id == user_id))
    user = result.scalar_one_or_none()
    if not user or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user_id
