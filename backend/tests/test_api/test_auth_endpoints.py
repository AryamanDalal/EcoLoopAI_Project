from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi import HTTPException

from app.api.v1.endpoints.auth import _get_user_service
from app.api.v1.schemas.auth_schemas import SessionResponse
from app.core.security import create_access_token, decode_access_token
from app.main import app


class TestAuthAPI:
    @pytest.fixture
    def mock_user_service(self):
        service = MagicMock()
        service.authenticate_session = AsyncMock()
        return service

    @pytest.fixture(autouse=True)
    def override_user_service(self, mock_user_service):
        app.dependency_overrides[_get_user_service] = lambda: mock_user_service
        yield
        app.dependency_overrides.clear()

    def test_login_supports_local_user_sessions(self, client, mock_user_service):
        session = SessionResponse(
            user_id=uuid4(),
            email="researcher@ecoloop.ai",
            role="user",
            auth_source="local",
        )
        mock_user_service.authenticate_session.return_value = session

        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": str(session.email),
                "password": "super-secret-password",
            },
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["token_type"] == "bearer"
        assert data["user_id"] == str(session.user_id)
        assert data["email"] == str(session.email)
        assert data["role"] == session.role
        assert data["auth_source"] == session.auth_source
        assert data["access_token"]

        token_payload = decode_access_token(data["access_token"])
        assert token_payload is not None
        assert token_payload["sub"] == str(session.user_id)
        assert token_payload["email"] == str(session.email)
        assert token_payload["role"] == session.role
        assert token_payload["auth_source"] == session.auth_source

    def test_login_propagates_local_user_auth_errors(self, client, mock_user_service):
        mock_user_service.authenticate_session.side_effect = HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account pending admin approval.",
        )

        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "pending@ecoloop.ai",
                "password": "super-secret-password",
            },
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["detail"] == "Account pending admin approval."

    def test_login_rejects_invalid_credentials(self, client, mock_user_service):
        mock_user_service.authenticate_session.side_effect = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "someone@ecoloop.ai",
                "password": "wrong-password",
            },
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["detail"] == "Invalid email or password"

    def test_get_me_returns_current_session_for_valid_token(self, client):
        session = SessionResponse(
            user_id=uuid4(),
            email="researcher@ecoloop.ai",
            role="researcher",
            auth_source="local",
        )
        token = create_access_token(
            {
                "sub": str(session.user_id),
                "email": str(session.email),
                "role": session.role,
                "auth_source": session.auth_source,
            }
        )

        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "user_id": str(session.user_id),
            "email": str(session.email),
            "role": session.role,
            "auth_source": session.auth_source,
        }

    def test_get_me_requires_authorization_header(self, client):
        response = client.get("/api/v1/auth/me")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.headers["www-authenticate"] == "Bearer"

    def test_get_me_rejects_invalid_token(self, client):
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.token.value"},
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.headers["www-authenticate"] == "Bearer"

    def test_get_me_rejects_tokens_missing_required_session_claims(self, client):
        stale_token = create_access_token(
            {
                "sub": str(uuid4()),
                "email": "researcher@ecoloop.ai",
            }
        )

        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {stale_token}"},
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.headers["www-authenticate"] == "Bearer"
