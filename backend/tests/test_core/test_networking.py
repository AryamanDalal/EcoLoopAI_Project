"""Tests for CORS configuration, health endpoint, API versioning, malformed requests, auth header parsing."""

from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.v1.endpoints.auth import _get_user_service
from app.api.v1.schemas.auth_schemas import SessionResponse
from app.core.security import create_access_token
from app.core.settings import settings
from app.main import app

API_TITLE = f"{settings.project_name} API"


class TestHealthEndpoint:
    """Tests for GET /health."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_health_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == status.HTTP_200_OK

    def test_health_response_body(self, client):
        data = client.get("/health").json()
        assert data["status"] == "healthy"
        assert API_TITLE in data["message"]

    def test_health_is_accessible_without_auth(self, client):
        """Health endpoint must be publicly reachable (no Bearer token)."""
        resp = client.get("/health")
        assert resp.status_code == status.HTTP_200_OK


class TestRootEndpoint:
    """Tests for GET /."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_root_returns_200(self, client):
        resp = client.get("/")
        assert resp.status_code == status.HTTP_200_OK

    def test_root_contains_version(self, client):
        data = client.get("/").json()
        assert "version" in data
        assert data["version"] == "1.0.0"

    def test_root_contains_docs_link(self, client):
        data = client.get("/").json()
        assert data["docs"] == "/docs"

    def test_root_welcome_message(self, client):
        data = client.get("/").json()
        assert API_TITLE in data["message"]


class TestAPIVersioning:
    """Tests that all API routes live under /api/v1."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_versioned_auth_endpoint_exists(self, client):
        # 401 = route found but no bearer token; this path never touches the DB
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_unversioned_auth_returns_404(self, client):
        resp = client.get("/auth/me")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_wrong_version_returns_404(self, client):
        resp = client.get("/api/v2/auth/me")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_versioned_contact_endpoint_exists(self, client):
        resp = client.post("/api/v1/contact", json={})
        # 422 = found the route, bad payload
        assert resp.status_code != status.HTTP_404_NOT_FOUND

    def test_versioned_lora_endpoint_exists(self, client):
        resp = client.get("/api/v1/lora/models")
        assert resp.status_code != status.HTTP_404_NOT_FOUND


class TestCORSConfiguration:
    """Tests for CORS middleware behaviour in development mode."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_options_preflight_returns_cors_headers(self, client):
        """In dev mode, the regex-based CORS should allow any origin."""
        resp = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization, Content-Type",
            },
        )
        assert resp.status_code == status.HTTP_200_OK
        assert "access-control-allow-origin" in resp.headers

    def test_cors_allows_authorization_header(self, client):
        resp = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization",
            },
        )
        allowed = resp.headers.get("access-control-allow-headers", "")
        # The wildcard "*" or explicit "authorization" should be present
        assert "*" in allowed or "authorization" in allowed.lower()

    def test_cors_allows_common_methods(self, client):
        resp = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        allowed_methods = resp.headers.get("access-control-allow-methods", "")
        # In dev mode with allow_methods=["*"], all methods are returned
        assert "POST" in allowed_methods or "*" in allowed_methods

    def test_simple_get_includes_cors_origin_header(self, client):
        resp = client.get(
            "/health",
            headers={"Origin": "http://localhost:3000"},
        )
        assert resp.status_code == status.HTTP_200_OK
        # Dev mode uses allow_origin_regex=".*" which echoes back the origin
        origin_header = resp.headers.get("access-control-allow-origin", "")
        assert origin_header in ("*", "http://localhost:3000")


class TestMalformedRequests:
    """Tests that malformed request bodies are handled gracefully."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_invalid_json_body(self, client):
        resp = client.post(
            "/api/v1/auth/login",
            content=b"{bad json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_empty_json_object(self, client):
        resp = client.post("/api/v1/auth/login", json={})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_null_json_body(self, client):
        resp = client.post(
            "/api/v1/auth/login",
            content=b"null",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_array_instead_of_object(self, client):
        resp = client.post(
            "/api/v1/auth/login",
            content=b'[{"email":"a@b.com"}]',
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_wrong_content_type_with_json_body(self, client):
        resp = client.post(
            "/api/v1/auth/login",
            content=b'{"email":"a@b.com","password":"x"}',
            headers={"Content-Type": "text/plain"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_extra_fields_are_ignored(self, client):
        """FastAPI/Pydantic should ignore extra fields, not crash."""
        mock_service = MagicMock()
        mock_service.authenticate_session = AsyncMock(
            return_value=SessionResponse(
                user_id=uuid4(),
                email="user@example.com",
                role="user",
                auth_source="local",
            )
        )
        app.dependency_overrides[_get_user_service] = lambda: mock_service
        try:
            resp = client.post(
                "/api/v1/auth/login",
                json={
                    "email": "user@example.com",
                    "password": "correct-password",
                    "unexpected_field": "hello",
                },
            )
            # Should still process normally (200 for valid creds)
            assert resp.status_code == status.HTTP_200_OK
        finally:
            app.dependency_overrides.clear()


class TestAuthHeaderParsing:
    """Tests that the Authorization header is parsed correctly across endpoints."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_valid_bearer_token_accepted(self, client):
        token = create_access_token(
            {
                "sub": str(uuid4()),
                "email": "test@ecoloop.ai",
                "role": "researcher",
                "auth_source": "local",
            }
        )
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == status.HTTP_200_OK

    def test_missing_auth_header_returns_401(self, client):
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert resp.headers.get("www-authenticate") == "Bearer"

    def test_malformed_auth_header_no_bearer_prefix(self, client):
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Token abc123"},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_bearer_with_empty_token(self, client):
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer "},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_multiple_spaces_in_header(self, client):
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer  extra  spaces"},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_only_bearer_keyword(self, client):
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer"},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_expired_token_returns_401(self, client):
        from datetime import timedelta

        token = create_access_token(
            {
                "sub": str(uuid4()),
                "email": "test@ecoloop.ai",
                "role": "researcher",
                "auth_source": "local",
            },
            expires_delta=timedelta(seconds=-10),
        )
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_token_missing_required_claims_returns_401(self, client):
        token = create_access_token({"sub": str(uuid4())})
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


class TestRequestIDMiddleware:
    """Tests that the request-logging middleware propagates X-Request-ID."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_response_includes_request_id(self, client):
        resp = client.get("/health")
        assert "x-request-id" in resp.headers

    def test_custom_request_id_is_echoed(self, client):
        custom_id = "my-custom-request-123"
        resp = client.get(
            "/health",
            headers={"X-Request-ID": custom_id},
        )
        assert resp.headers["x-request-id"] == custom_id

    def test_auto_generated_request_id_is_uuid(self, client):
        resp = client.get("/health")
        rid = resp.headers["x-request-id"]
        # Should look like a UUID
        assert len(rid) == 36
        assert rid.count("-") == 4
