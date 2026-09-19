from uuid import uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock

from app.api.dependencies import get_current_user_id, get_ratings_service
from app.main import app
from app.services.ratings_service import RatingImageNotFoundError, RatingResult


class TestRatingsAPI:
    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture
    def mock_ratings_service(self):
        mock_service = MagicMock()
        mock_service.create_or_update_rating = AsyncMock()
        return mock_service

    @pytest.fixture(autouse=True)
    def setup_and_teardown(self, mock_ratings_service, sample_user):
        def override_get_ratings_service():
            return mock_ratings_service

        async def override_get_current_user_id():
            return sample_user["id"]

        app.dependency_overrides[get_ratings_service] = override_get_ratings_service
        app.dependency_overrides[get_current_user_id] = override_get_current_user_id

        yield

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_create_rating_success(
        self,
        client: TestClient,
        mock_ratings_service: MagicMock,
        sample_image,
    ):
        image_id = sample_image["id"]
        mock_ratings_service.create_or_update_rating.return_value = RatingResult(
            image_id=image_id,
            rating_value=4,
            average_human_rating=4.0,
            total_ratings=1,
        )

        response = client.post(
            "/api/v1/ratings",
            json={"image_id": str(image_id), "rating_value": 4},
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data == {
            "image_id": str(image_id),
            "rating_value": 4,
            "average_human_rating": 4.0,
            "total_ratings": 1,
        }

    @pytest.mark.asyncio
    async def test_update_rating_success(
        self,
        client: TestClient,
        mock_ratings_service: MagicMock,
        sample_image,
    ):
        image_id = sample_image["id"]
        mock_ratings_service.create_or_update_rating.return_value = RatingResult(
            image_id=image_id,
            rating_value=5,
            average_human_rating=4.5,
            total_ratings=2,
        )

        response = client.post(
            "/api/v1/ratings",
            json={"image_id": str(image_id), "rating_value": 5},
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["rating_value"] == 5
        assert data["average_human_rating"] == 4.5
        assert data["total_ratings"] == 2

    @pytest.mark.asyncio
    async def test_invalid_rating_value_returns_422(
        self,
        client: TestClient,
        mock_ratings_service: MagicMock,
        sample_image,
    ):
        response = client.post(
            "/api/v1/ratings",
            json={"image_id": str(sample_image["id"]), "rating_value": 6},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        mock_ratings_service.create_or_update_rating.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_missing_image_returns_404(
        self,
        client: TestClient,
        mock_ratings_service: MagicMock,
    ):
        image_id = uuid4()
        mock_ratings_service.create_or_update_rating.side_effect = (
            RatingImageNotFoundError(f"Image with ID {image_id} not found")
        )

        response = client.post(
            "/api/v1/ratings",
            json={"image_id": str(image_id), "rating_value": 4},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "not found" in response.json()["detail"].lower()
