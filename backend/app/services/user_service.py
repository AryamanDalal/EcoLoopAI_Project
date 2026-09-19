"""Local-account lifecycle: registration, email verification, login, invites.

Works against ``public.auth_users`` (app/db/models.AuthUser) through an async
SQLAlchemy session; the Supabase-backed repositories are not involved. Email is
delivered through whichever backend ``get_email_service`` selects.

Two deliberate choices worth knowing:

* Logins for unknown emails still run a bcrypt comparison against a dummy hash
  so a wrong-email attempt takes as long as a wrong-password attempt; otherwise
  the generic "Invalid email or password" message could be defeated by timing.
* Emails are sent after the database commit and a transport failure is logged
  but never fails the request. The account already exists at that point, so a
  500 would leave the user unable to retry registration ("Email already
  registered") while believing it failed.
"""

import secrets
from logging import getLogger
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas.auth_schemas import SessionResponse
from app.api.v1.schemas.user_schemas import RegisterRequest, UpdateProfileRequest
from app.core.security import (
    create_email_verification_token,
    decode_email_verification_token,
    hash_password,
    verify_password,
)
from app.db.models import AuthUser
from app.services.email_service import get_email_service

logger = getLogger(__name__)

# Compared against when the email is unknown so the failure path costs one
# bcrypt verification either way (see module docstring).
_DUMMY_PASSWORD_HASH = hash_password("timing-equalizer")


class UserService:
    """Account operations for local (email + password) users."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.email_service = get_email_service()

    async def _send_email_safely(self, description: str, coro) -> None:
        """Await an email send; log transport failures instead of raising."""
        try:
            await coro
        except Exception:
            logger.error("Failed to send %s", description, exc_info=True)

    async def register(self, data: RegisterRequest) -> AuthUser:
        """Create a pending-verification account and send the verification email."""
        if data.password != data.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Passwords do not match",
            )

        existing = await self.db.execute(
            select(AuthUser).where(AuthUser.email == data.email.lower())
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

        # Self-registration is auto-approved: a fresh install has no admin to
        # approve anyone, so requiring approval would make it unusable. The
        # admin_approval column and approve_user() remain for invited/manual
        # moderation flows.
        user = AuthUser(
            email=data.email.lower(),
            password_hash=hash_password(data.password),
            display_name=data.display_name,
            email_status="pending",
            admin_approval="approved",
            role="user",
        )
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)

        # The on_auth_user_created trigger (supabase/migrations/20260323_...)
        # normally creates the public.users profile row; this is a no-op there
        # (ON CONFLICT DO NOTHING) and a safety net for databases without the
        # trigger. It must never fail registration, which has already committed.
        try:
            await self.db.execute(
                text(
                    """
                    INSERT INTO public.users (id, role, created_at)
                    VALUES (:id, 'authenticated', NOW())
                    ON CONFLICT (id) DO NOTHING
                    """
                ),
                {"id": user.id},
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            logger.warning(
                "Could not ensure public.users row for user_id=%s",
                user.id,
                exc_info=True,
            )

        token = create_email_verification_token(str(user.id))
        await self._send_email_safely(
            f"verification email for user_id={user.id}",
            self.email_service.send_verification_email(user.email, token),
        )
        logger.info("Registered user_id=%s", user.id)
        return user

    async def _user_from_verification_token(
        self, token: str, *, unknown_user_status: int
    ) -> AuthUser:
        """Resolve a verification/invite token to its user.

        Raises 400 for an invalid or expired token and ``unknown_user_status``
        when the token is valid but its user no longer exists.
        """
        user_id_str = decode_email_verification_token(token)
        if not user_id_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification token",
            )

        result = await self.db.execute(
            select(AuthUser).where(AuthUser.id == UUID(user_id_str))
        )
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=unknown_user_status,
                detail="User not found",
            )
        return user

    async def verify_email(self, token: str) -> AuthUser:
        """Mark the token's user as email-verified (idempotent)."""
        user = await self._user_from_verification_token(
            token, unknown_user_status=status.HTTP_404_NOT_FOUND
        )

        if user.email_status == "verified":
            return user

        user.email_status = "verified"
        await self.db.commit()
        await self.db.refresh(user)
        logger.info("Email verified for user_id=%s", user.id)
        return user

    async def accept_invite(self, token: str, password: str) -> AuthUser:
        """Complete an admin invite: set the password and activate the account.

        The invite email carries an email-verification token, so accepting it
        also proves ownership of the address.
        """
        user = await self._user_from_verification_token(
            token, unknown_user_status=status.HTTP_400_BAD_REQUEST
        )

        user.password_hash = hash_password(password)
        user.email_status = "verified"
        user.admin_approval = "approved"
        await self.db.commit()
        await self.db.refresh(user)
        logger.info("Invite accepted for user_id=%s", user.id)
        return user

    @staticmethod
    def _build_session(user: AuthUser) -> SessionResponse:
        return SessionResponse(
            user_id=user.id,
            email=user.email,
            role=user.role,
            auth_source="local",
        )

    async def _authenticate_user(self, email: str, password: str) -> AuthUser:
        result = await self.db.execute(
            select(AuthUser).where(AuthUser.email == email.lower())
        )
        user = result.scalar_one_or_none()

        if user is None:
            # Burn a bcrypt verification so unknown emails are not
            # distinguishable from wrong passwords by response time.
            verify_password(password, _DUMMY_PASSWORD_HASH)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        if not verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        if user.email_status != "verified":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Email not verified. Check your inbox for the verification link.",
            )

        if user.admin_approval != "approved":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account pending admin approval.",
            )

        return user

    async def authenticate_session(self, email: str, password: str) -> SessionResponse:
        """Validate credentials and describe the resulting session."""
        user = await self._authenticate_user(email, password)
        return self._build_session(user)

    async def approve_user(self, user_id: UUID) -> AuthUser:
        """Approve a pending user (admin action) and notify them."""
        result = await self.db.execute(select(AuthUser).where(AuthUser.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        user.admin_approval = "approved"
        await self.db.commit()
        await self.db.refresh(user)

        await self._send_email_safely(
            f"approval notification for user_id={user.id}",
            self.email_service.send_approval_notification(user.email),
        )
        logger.info("User user_id=%s approved by admin", user.id)
        return user

    async def invite_user(self, email: str, role: str = "user") -> AuthUser:
        """Create a pre-approved account and email an accept-invite link.

        The account gets an unguessable random password; the invitee chooses
        their own through ``accept_invite``.
        """
        existing = await self.db.execute(
            select(AuthUser).where(AuthUser.email == email.lower())
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

        user = AuthUser(
            email=email.lower(),
            password_hash=hash_password(secrets.token_urlsafe(32)),
            email_status="pending",
            admin_approval="approved",
            role=role,
        )
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)

        token = create_email_verification_token(str(user.id))
        await self._send_email_safely(
            f"invite email for user_id={user.id}",
            self.email_service.send_invite_email(user.email, token),
        )
        logger.info("Invited user_id=%s with role=%s", user.id, role)
        return user

    async def get_profile(self, user_id: UUID) -> AuthUser:
        """Fetch a user by id or raise 404."""
        result = await self.db.execute(select(AuthUser).where(AuthUser.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        return user

    async def update_profile(
        self, user_id: UUID, data: UpdateProfileRequest
    ) -> AuthUser:
        """Apply the fields the caller explicitly set on the request."""
        user = await self.get_profile(user_id)

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(user, field, value)

        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def list_users(self) -> list[AuthUser]:
        """All users, newest first (admin use)."""
        result = await self.db.execute(
            select(AuthUser).order_by(AuthUser.created_at.desc())
        )
        return list(result.scalars().all())
