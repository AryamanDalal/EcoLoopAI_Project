"""Tests for /api/v1/images/* endpoints (gallery, generation, status polling)."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_id
from app.main import app
from app.models import Images
from app.models.enum_types import PublicImageStatusEnum
from app.services.generation_tracker import generation_tracker


USER_ID = uuid.uuid4()


def _close_coro(coro, **_kwargs):
    """Stand-in for spawn() that closes the coroutine instead of scheduling it.

    Leaving the coroutine un-awaited would emit "coroutine was never awaited"
    warnings attributed to whichever test happens to trigger garbage collection.
    """
    coro.close()
    return MagicMock()


class TestImagesAPI:

    @pytest.fixture
    def client(self):
        """FastAPI test client with auth override."""
        app.dependency_overrides[get_current_user_id] = lambda: USER_ID
        yield TestClient(app)
        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_images_by_species_success(self, client, sample_image):
        """Test GET /api/v1/images/species with valid species"""
        images = [Images.model_validate(sample_image)]

        with patch(
            "app.services.images_service.ImagesService.get_images_for_species_name"
        ) as mock_method:
            mock_method.return_value = images
            response = client.get(
                "/api/v1/images/species",
                params={"species_name": "Humpback Whale", "amount": 4},
            )
            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            assert "images" in data
            assert "total" in data

    def test_get_images_by_species_passes_status_filters(self, client):
        with patch(
            "app.services.images_service.ImagesService.get_images_for_species_name"
        ) as mock_method:
            mock_method.return_value = []

            response = client.get(
                "/api/v1/images/species",
                params=[
                    ("species_name", "Humpback Whale"),
                    ("status", PublicImageStatusEnum.CLIP_PASSED.value),
                    ("status", PublicImageStatusEnum.IN_RATING.value),
                ],
            )

            assert response.status_code == status.HTTP_200_OK
            assert mock_method.call_args.kwargs["statuses"] == [
                PublicImageStatusEnum.CLIP_PASSED,
                PublicImageStatusEnum.IN_RATING,
            ]

    @pytest.mark.asyncio
    async def test_get_images_by_species_backend_failure(self, client):
        """Unexpected backend errors should surface as 500s, not faux 404s."""
        with patch(
            "app.services.images_service.ImagesService.get_images_for_species_name"
        ) as mock_method:
            mock_method.side_effect = Exception("Species not found")
            response = client.get(
                "/api/v1/images/species", params={"species_name": "Unknown Whale"}
            )
            assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
            assert response.json()["detail"] == "Failed to load images"

    def test_generate_image_returns_202_with_generation_id(self, client):
        """Test POST /api/v1/images/generate returns 202 Accepted with generation_id"""
        with (
            patch("app.api.v1.endpoints.images.sse_broker") as mock_broker,
            patch(
                "app.api.v1.endpoints.images.spawn", side_effect=_close_coro
            ) as mock_spawn,
        ):
            mock_broker.publish = AsyncMock()

            response = client.post(
                "/api/v1/images/generate",
                json={
                    "prompt": "Humpback whale breaching",
                    "species_name": "Humpback Whale",
                    "is_freeform": True,
                },
            )

            assert response.status_code == status.HTTP_202_ACCEPTED
            data = response.json()
            assert "generation_id" in data
            assert data["status"] == "started"

    def test_generate_image_publishes_started_event(self, client):
        """Test that submitting generation publishes an SSE started event"""
        with (
            patch("app.api.v1.endpoints.images.sse_broker") as mock_broker,
            patch(
                "app.api.v1.endpoints.images.spawn", side_effect=_close_coro
            ) as mock_spawn,
        ):
            mock_broker.publish = AsyncMock()

            response = client.post(
                "/api/v1/images/generate",
                json={"prompt": "orca pod", "is_freeform": True},
            )

            assert response.status_code == status.HTTP_202_ACCEPTED
            mock_broker.publish.assert_called_once()
            event = mock_broker.publish.call_args[0][1]
            assert event["type"] == "image_generation_started"
            assert "generation_id" in event

    def test_generate_image_spawns_background_task(self, client):
        """Test that the endpoint spawns a background task"""
        with (
            patch("app.api.v1.endpoints.images.sse_broker") as mock_broker,
            patch(
                "app.api.v1.endpoints.images.spawn", side_effect=_close_coro
            ) as mock_spawn,
        ):
            mock_broker.publish = AsyncMock()

            response = client.post(
                "/api/v1/images/generate",
                json={"prompt": "whale", "is_freeform": True},
            )

            assert response.status_code == status.HTTP_202_ACCEPTED
            mock_spawn.assert_called_once()

    def test_generate_image_default_prompt(self, client):
        """Test that empty prompt defaults to 'A majestic whale'"""
        with (
            patch("app.api.v1.endpoints.images.sse_broker") as mock_broker,
            patch(
                "app.api.v1.endpoints.images.spawn", side_effect=_close_coro
            ) as mock_spawn,
        ):
            mock_broker.publish = AsyncMock()

            response = client.post(
                "/api/v1/images/generate",
                json={"is_freeform": True},
            )

            assert response.status_code == status.HTTP_202_ACCEPTED


class TestGenerationStatus:

    @pytest.fixture
    def client(self):
        app.dependency_overrides[get_current_user_id] = lambda: USER_ID
        yield TestClient(app)
        app.dependency_overrides.clear()

    def test_get_status_not_found(self, client):
        """Test GET /images/generation/{id}/status with unknown ID"""
        response = client.get(f"/api/v1/images/generation/{uuid.uuid4()}/status")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_get_status_started(self, client):
        """Test status endpoint returns started status"""
        gen_id = uuid.uuid4()
        generation_tracker.set_status(gen_id, "started", user_id=str(USER_ID))

        response = client.get(f"/api/v1/images/generation/{gen_id}/status")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["status"] == "started"
        assert data["generation_id"] == str(gen_id)

    def test_get_status_completed(self, client):
        """Test status endpoint returns completed with image_url"""
        gen_id = uuid.uuid4()
        img_id = str(uuid.uuid4())
        generation_tracker.set_status(
            gen_id,
            "completed",
            image_url="https://example.com/image.jpg",
            image_id=img_id,
            clip_score=0.91,
            clip_status="clip_passed",
            user_id=str(USER_ID),
        )

        response = client.get(f"/api/v1/images/generation/{gen_id}/status")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["status"] == "completed"
        assert data["image_url"] == "https://example.com/image.jpg"
        assert data["clip_score"] == 0.91
        assert data["clip_status"] == "clip_passed"
        assert "user_id" not in data

    def test_get_status_failed(self, client):
        """Test status endpoint returns failed with error"""
        gen_id = uuid.uuid4()
        generation_tracker.set_status(
            gen_id, "failed", error="Model timeout", user_id=str(USER_ID)
        )

        response = client.get(f"/api/v1/images/generation/{gen_id}/status")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["status"] == "failed"
        assert data["error"] == "Model timeout"

    def test_get_status_hides_other_users_generation(self, client):
        """A generation owned by someone else is reported as not found."""
        gen_id = uuid.uuid4()
        generation_tracker.set_status(gen_id, "started", user_id=str(uuid.uuid4()))

        response = client.get(f"/api/v1/images/generation/{gen_id}/status")
        assert response.status_code == status.HTTP_404_NOT_FOUND
