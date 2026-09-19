"""Tests for POST /api/v1/clip/evaluate."""

from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.dependencies import get_clip_service, get_current_user_id
from app.api.v1.endpoints.clip import ImageDownloadError
from app.core.settings import settings
from app.main import app
from app.models import PublicImageStatusEnum

# .env.test points SUPABASE_URL at the local stack; URLs must share its host.
STORAGE_HOST = settings.supabase_url.rstrip("/")
EVALUATE_URL = "/api/v1/clip/evaluate"


class TestClipAPI:

    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture
    def mock_clip_service(self):
        service = MagicMock()
        service.threshold = 0.5
        service.evaluate_and_update_image = AsyncMock()
        return service

    @pytest.fixture(autouse=True)
    def setup_and_teardown(self, mock_clip_service):
        app.dependency_overrides[get_clip_service] = lambda: mock_clip_service
        app.dependency_overrides[get_current_user_id] = lambda: uuid4()

        yield

        app.dependency_overrides.clear()

    def test_clip_image_success(
        self,
        client: TestClient,
        sample_generated_image,
        mock_clip_service: MagicMock,
    ):
        """Test successful CLIP scoring of an image"""
        image_id = sample_generated_image["image_id"]
        mock_clip_service.evaluate_and_update_image.return_value = (
            0.85,
            PublicImageStatusEnum.CLIP_PASSED,
        )

        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(image_id),
                "image_url": f"{STORAGE_HOST}/storage/v1/object/public/whale.jpg",
            },
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        assert data["clip_score"] == 0.85
        assert data["passes_threshold"] is True
        assert data["threshold"] == 0.5
        assert data["status"] == "clip_passed"
        assert "passed" in data["message"].lower()
        mock_clip_service.evaluate_and_update_image.assert_awaited_once()

    def test_clip_image_not_found(
        self,
        client: TestClient,
        mock_clip_service: MagicMock,
    ):
        """Test CLIP scoring when image not found"""
        image_id = UUID("50dcb7b4-b489-433d-96e7-f7a06d2fd8f2")
        mock_clip_service.evaluate_and_update_image.side_effect = ValueError(
            f"Image with ID {image_id} not found"
        )

        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(image_id),
                "image_url": f"{STORAGE_HOST}/storage/v1/object/public/missing.jpg",
            },
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "not found" in response.json()["detail"].lower()
        mock_clip_service.evaluate_and_update_image.assert_awaited_once()

    def test_clip_image_below_threshold(
        self,
        client: TestClient,
        sample_generated_image,
        mock_clip_service: MagicMock,
    ):
        """Test CLIP scoring when the image scores below the threshold"""
        image_id = sample_generated_image["image_id"]
        mock_clip_service.evaluate_and_update_image.return_value = (
            0.35,
            PublicImageStatusEnum.CLIP_FAILED,
        )

        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(image_id),
                "image_url": f"{STORAGE_HOST}/storage/v1/object/public/blurry.jpg",
            },
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        assert data["clip_score"] == 0.35
        assert data["passes_threshold"] is False
        assert data["threshold"] == 0.5
        assert data["status"] == "clip_failed"
        assert "failed" in data["message"].lower()
        mock_clip_service.evaluate_and_update_image.assert_awaited_once()

    def test_clip_image_download_failure_returns_400(
        self,
        client: TestClient,
        sample_generated_image,
        mock_clip_service: MagicMock,
    ):
        mock_clip_service.evaluate_and_update_image.side_effect = ImageDownloadError(
            "Could not load image from URL: 403"
        )

        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(sample_generated_image["image_id"]),
                "image_url": f"{STORAGE_HOST}/storage/v1/object/public/gone.jpg",
            },
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "download" in response.json()["detail"].lower()

    def test_clip_image_unexpected_error_returns_500(
        self,
        client: TestClient,
        sample_generated_image,
        mock_clip_service: MagicMock,
    ):
        mock_clip_service.evaluate_and_update_image.side_effect = RuntimeError(
            "model crashed"
        )

        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(sample_generated_image["image_id"]),
                "image_url": f"{STORAGE_HOST}/storage/v1/object/public/whale.jpg",
            },
        )

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert response.json()["detail"] == "Failed to evaluate image"
        assert "model crashed" not in response.text

    def test_clip_rejects_foreign_host_url(
        self,
        client: TestClient,
        sample_generated_image,
        mock_clip_service: MagicMock,
    ):
        """URLs outside the project's storage host must be refused (SSRF guard)."""
        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(sample_generated_image["image_id"]),
                "image_url": "http://169.254.169.254/latest/meta-data/",
            },
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        mock_clip_service.evaluate_and_update_image.assert_not_awaited()

    def test_clip_requires_authentication(
        self,
        client: TestClient,
        sample_generated_image,
        mock_clip_service: MagicMock,
    ):
        app.dependency_overrides.pop(get_current_user_id)

        response = client.post(
            EVALUATE_URL,
            json={
                "image_id": str(sample_generated_image["image_id"]),
                "image_url": f"{STORAGE_HOST}/storage/v1/object/public/whale.jpg",
            },
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        mock_clip_service.evaluate_and_update_image.assert_not_awaited()
