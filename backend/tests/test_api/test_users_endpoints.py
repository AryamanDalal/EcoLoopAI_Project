"""Tests for /api/v1/users/* endpoints (register, verify, accept invite, profile)."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from app.api.v1.endpoints.users import _get_user_service
from app.main import app


def make_user(**overrides):
    now = datetime(2026, 3, 12, 12, 0, 0)
    data = {
        "id": uuid4(),
        "email": "user@ecoloop.ai",
        "display_name": "EcoLoop User",
        "username": "ecouser",
        "organization": "EcoLoop",
        "bio": "Marine robotics researcher",
        "role": "user",
        "email_status": "verified",
        "admin_approval": "approved",
        "created_at": now,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


class TestUsersAPI:
    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture
    def mock_user_service(self):
        service = MagicMock()
        service.register = AsyncMock()
        service.verify_email = AsyncMock()
        service.accept_invite = AsyncMock()
        service.get_profile = AsyncMock()
        service.update_profile = AsyncMock()
        return service

    @pytest.fixture(autouse=True)
    def setup_and_teardown(self, mock_user_service, sample_user):
        from app.api.dependencies import get_current_user_id

        app.dependency_overrides[_get_user_service] = lambda: mock_user_service
        app.dependency_overrides[get_current_user_id] = lambda: sample_user["id"]

        yield

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_register_returns_user_payload(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        user = make_user(
            email_status="pending", admin_approval="pending", username=None
        )
        mock_user_service.register.return_value = user

        response = client.post(
            "/api/v1/users/register",
            json={
                "email": user.email,
                "password": "super-secret-password",
                "confirm_password": "super-secret-password",
                "display_name": user.display_name,
            },
        )

        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["email"] == user.email
        assert data["display_name"] == user.display_name
        assert data["username"] is None
        assert data["email_status"] == "pending"

    @pytest.mark.asyncio
    async def test_verify_email_returns_message(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        mock_user_service.verify_email.return_value = make_user()

        response = client.post(
            "/api/v1/users/verify-email",
            json={"token": "verification-token"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "Email verified successfully"}

    def test_accept_invite_sets_password_and_returns_message(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        mock_user_service.accept_invite.return_value = make_user()

        response = client.post(
            "/api/v1/users/accept-invite",
            json={"token": "invite-token", "password": "chosen-password-123"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "Invite accepted. You can now log in."}
        mock_user_service.accept_invite.assert_awaited_once_with(
            "invite-token", "chosen-password-123"
        )

    def test_accept_invite_rejects_short_password(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        response = client.post(
            "/api/v1/users/accept-invite",
            json={"token": "invite-token", "password": "short"},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        mock_user_service.accept_invite.assert_not_awaited()

    def test_accept_invite_propagates_invalid_token(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        mock_user_service.accept_invite.side_effect = HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invite token",
        )

        response = client.post(
            "/api/v1/users/accept-invite",
            json={"token": "stale", "password": "chosen-password-123"},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["detail"] == "Invalid or expired invite token"

    def test_users_login_route_is_gone(self, client: TestClient):
        """Login lives only at /auth/login; the duplicate /users/login was removed."""
        response = client.post(
            "/api/v1/users/login",
            json={"email": "user@ecoloop.ai", "password": "super-secret-password"},
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.asyncio
    async def test_profile_get_returns_username(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        user = make_user()
        mock_user_service.get_profile.return_value = user

        response = client.get("/api/v1/users/profile")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["username"] == user.username

    @pytest.mark.asyncio
    async def test_profile_update_accepts_username(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        updated_user = make_user(username="updated-user", organization="Updated Org")
        mock_user_service.update_profile.return_value = updated_user

        response = client.put(
            "/api/v1/users/profile",
            json={
                "display_name": updated_user.display_name,
                "username": updated_user.username,
                "organization": updated_user.organization,
                "bio": updated_user.bio,
            },
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["username"] == "updated-user"
        assert data["organization"] == "Updated Org"
