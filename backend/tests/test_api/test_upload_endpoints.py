"""Tests for POST /api/v1/uploads (community image uploads)."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_id
from app.api.v1.endpoints.uploads import (
    _get_optional_clip_service,
    _get_upload_service,
)
from app.main import app

MAX_UPLOAD_BYTES = 1024


class TestUploadAPI:

    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture
    def mock_upload_service(self):
        service = MagicMock()
        service.handle_upload = AsyncMock()
        return service

    @pytest.fixture(autouse=True)
    def setup_and_teardown(self, mock_upload_service):
        app.dependency_overrides[_get_upload_service] = lambda: mock_upload_service
        app.dependency_overrides[_get_optional_clip_service] = lambda: None
        # No Authorization header is sent in these tests, so the auth dependency
        # is overridden directly (the dev bypass is off by default).
        app.dependency_overrides[get_current_user_id] = lambda: uuid4()

        # A small limit keeps the oversized-upload test cheap.
        with patch("app.api.v1.endpoints.uploads.settings") as mock_settings:
            mock_settings.max_upload_bytes = MAX_UPLOAD_BYTES
            yield

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_upload_returns_clip_result_contract(
        self,
        client: TestClient,
        mock_upload_service: MagicMock,
    ):
        image_id = uuid4()
        mock_upload_service.handle_upload.return_value = {
            "image_id": image_id,
            "public_url": "https://example.com/uploads/whale.jpg",
            "status": "clip_passed",
            "clip_score": 0.91,
            "message": "Upload stored successfully and passed CLIP moderation.",
        }

        response = client.post(
            "/api/v1/uploads",
            data={
                "consent": "creative_commons",
                "notes": "surface breach",
                "species_name": "Humpback Whale",
            },
            files={"file": ("whale.jpg", b"fake-image-bytes", "image/jpeg")},
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data == {
            "image_id": str(image_id),
            "public_url": "https://example.com/uploads/whale.jpg",
            "status": "clip_passed",
            "clip_score": 0.91,
            "message": "Upload stored successfully and passed CLIP moderation.",
        }

        call_kwargs = mock_upload_service.handle_upload.await_args.kwargs
        assert call_kwargs["filename"] == "whale.jpg"
        assert call_kwargs["file_bytes"] == b"fake-image-bytes"
        assert call_kwargs["content_type"] == "image/jpeg"
        assert call_kwargs["consent"] == "creative_commons"
        assert call_kwargs["notes"] == "surface breach"
        assert call_kwargs["species_name"] == "Humpback Whale"
        assert call_kwargs["clip_service"] is None
        assert isinstance(call_kwargs["user_id"], UUID)

    @pytest.mark.asyncio
    async def test_upload_returns_pending_clip_when_moderation_degraded(
        self,
        client: TestClient,
        mock_upload_service: MagicMock,
    ):
        image_id = uuid4()
        mock_upload_service.handle_upload.return_value = {
            "image_id": image_id,
            "public_url": "https://example.com/uploads/pending.jpg",
            "status": "pending_clip",
            "clip_score": None,
            "message": "Upload stored successfully. CLIP moderation is pending due to a temporary issue.",
        }

        response = client.post(
            "/api/v1/uploads",
            data={"consent": "licensed"},
            files={"file": ("pending.jpg", b"fake-image-bytes", "image/jpeg")},
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["image_id"] == str(image_id)
        assert data["status"] == "pending_clip"
        assert data["clip_score"] is None
        assert "pending" in data["message"].lower()

    def test_upload_rejects_non_image_content_type(
        self,
        client: TestClient,
        mock_upload_service: MagicMock,
    ):
        response = client.post(
            "/api/v1/uploads",
            data={"consent": "licensed"},
            files={"file": ("notes.txt", b"not an image", "text/plain")},
        )

        assert response.status_code == status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
        mock_upload_service.handle_upload.assert_not_awaited()

    def test_upload_rejects_oversized_file(
        self,
        client: TestClient,
        mock_upload_service: MagicMock,
    ):
        response = client.post(
            "/api/v1/uploads",
            data={"consent": "licensed"},
            files={"file": ("huge.jpg", b"x" * (MAX_UPLOAD_BYTES + 1), "image/jpeg")},
        )

        assert response.status_code == status.HTTP_413_CONTENT_TOO_LARGE
        mock_upload_service.handle_upload.assert_not_awaited()

    def test_upload_accepts_file_at_size_limit(
        self,
        client: TestClient,
        mock_upload_service: MagicMock,
    ):
        mock_upload_service.handle_upload.return_value = {
            "image_id": uuid4(),
            "public_url": "https://example.com/uploads/limit.jpg",
            "status": "clip_passed",
            "clip_score": 0.8,
            "message": "ok",
        }

        response = client.post(
            "/api/v1/uploads",
            data={"consent": "licensed"},
            files={"file": ("limit.jpg", b"x" * MAX_UPLOAD_BYTES, "image/jpeg")},
        )

        assert response.status_code == status.HTTP_200_OK
        call_kwargs = mock_upload_service.handle_upload.await_args.kwargs
        assert len(call_kwargs["file_bytes"]) == MAX_UPLOAD_BYTES
