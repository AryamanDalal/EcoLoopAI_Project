"""
Tests for UserService.
Covers accept_invite, the login timing equaliser for unknown emails, and the
non-fatal email send after registration/invite.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.security import (
    create_email_verification_token,
    hash_password,
    verify_password,
)
from app.db.models import AuthUser
from app.services.user_service import UserService


def _make_user(**overrides) -> AuthUser:
    user = AuthUser(
        id=uuid4(),
        email="invitee@example.com",
        password_hash=hash_password("random-temp-password"),
        email_status="pending",
        admin_approval="approved",
        role="user",
    )
    for key, value in overrides.items():
        setattr(user, key, value)
    return user


def _db_returning(user):
    """AsyncSession stand-in whose execute() resolves to ``user``."""
    db = AsyncMock()
    db.add = MagicMock()  # Session.add is synchronous
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    db.execute = AsyncMock(return_value=result)
    return db


@pytest.fixture
def email_service():
    svc = MagicMock()
    svc.send_verification_email = AsyncMock()
    svc.send_invite_email = AsyncMock()
    svc.send_approval_notification = AsyncMock()
    return svc


@pytest.fixture(autouse=True)
def patch_email_service(email_service):
    with patch(
        "app.services.user_service.get_email_service", return_value=email_service
    ):
        yield


class TestAcceptInvite:

    @pytest.mark.asyncio
    async def test_sets_password_and_activates(self):
        user = _make_user()
        db = _db_returning(user)
        token = create_email_verification_token(str(user.id))

        result = await UserService(db).accept_invite(token, "new-password-123")

        assert result is user
        assert verify_password("new-password-123", user.password_hash)
        assert user.email_status == "verified"
        assert user.admin_approval == "approved"
        db.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_invalid_token_is_400(self):
        db = _db_returning(None)

        with pytest.raises(HTTPException) as exc_info:
            await UserService(db).accept_invite("not-a-token", "new-password-123")

        assert exc_info.value.status_code == 400
        db.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unknown_user_is_400(self):
        db = _db_returning(None)
        token = create_email_verification_token(str(uuid4()))

        with pytest.raises(HTTPException) as exc_info:
            await UserService(db).accept_invite(token, "new-password-123")

        assert exc_info.value.status_code == 400


class TestAuthenticate:

    @pytest.mark.asyncio
    async def test_unknown_email_still_runs_bcrypt(self):
        """Unknown emails burn a bcrypt check so they take as long as a wrong
        password (no user-enumeration timing oracle)."""
        db = _db_returning(None)

        with patch("app.services.user_service.verify_password") as mock_verify:
            with pytest.raises(HTTPException) as exc_info:
                await UserService(db)._authenticate_user("nobody@example.com", "pw")

        assert exc_info.value.status_code == 401
        mock_verify.assert_called_once()

    @pytest.mark.asyncio
    async def test_wrong_password_is_401(self):
        user = _make_user(email_status="verified")
        db = _db_returning(user)

        with pytest.raises(HTTPException) as exc_info:
            await UserService(db)._authenticate_user(user.email, "wrong")

        assert exc_info.value.status_code == 401


class TestEmailFailuresAreNonFatal:

    @pytest.mark.asyncio
    async def test_invite_survives_email_transport_error(self, email_service):
        email_service.send_invite_email.side_effect = RuntimeError("smtp down")
        db = _db_returning(None)

        user = await UserService(db).invite_user("new@example.com", role="user")

        assert user.email == "new@example.com"
        assert user.admin_approval == "approved"
        db.commit.assert_awaited_once()
        email_service.send_invite_email.assert_awaited_once()
