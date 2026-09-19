"""Tests for the admin-only /api/v1/admin/users endpoints."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from app.api.dependencies import require_admin
from app.api.v1.endpoints.admin import _get_user_service
from app.main import app


def make_user(**overrides):
    now = datetime(2026, 3, 12, 12, 0, 0)
    data = {
        "id": uuid4(),
        "email": "admin-target@ecoloop.ai",
        "display_name": "Target User",
        "username": "target",
        "organization": "EcoLoop",
        "bio": "Target bio",
        "role": "user",
        "email_status": "verified",
        "admin_approval": "approved",
        "created_at": now,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


class TestAdminAPI:
    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture
    def mock_user_service(self):
        service = MagicMock()
        service.list_users = AsyncMock()
        service.approve_user = AsyncMock()
        service.invite_user = AsyncMock()
        return service

    @pytest.fixture(autouse=True)
    def setup_and_teardown(self, mock_user_service):
        admin_id = uuid4()
        app.dependency_overrides[_get_user_service] = lambda: mock_user_service
        app.dependency_overrides[require_admin] = lambda: admin_id

        yield

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_list_users_requires_admin_and_returns_users(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        mock_user_service.list_users.return_value = [
            make_user(username="one"),
            make_user(username="two"),
        ]

        response = client.get("/api/v1/admin/users")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["total"] == 2
        assert [user["username"] for user in data["users"]] == ["one", "two"]

    @pytest.mark.asyncio
    async def test_approve_user_requires_admin(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        approved = make_user(admin_approval="approved")
        mock_user_service.approve_user.return_value = approved

        response = client.post(
            "/api/v1/admin/users/approve",
            json={"user_id": str(approved.id)},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["admin_approval"] == "approved"

    @pytest.mark.asyncio
    async def test_invite_user_requires_admin(
        self,
        client: TestClient,
        mock_user_service: MagicMock,
    ):
        invited = make_user(email="invitee@ecoloop.ai", email_status="pending")
        mock_user_service.invite_user.return_value = invited

        response = client.post(
            "/api/v1/admin/users/invite",
            json={"email": invited.email, "role": "user"},
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["email"] == invited.email

    def test_list_users_returns_403_for_non_admin(self, client: TestClient):
        def reject_non_admin():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin access required",
            )

        app.dependency_overrides[require_admin] = reject_non_admin

        response = client.get("/api/v1/admin/users")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["detail"] == "Admin access required"
