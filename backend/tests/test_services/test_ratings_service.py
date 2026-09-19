from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.models import Images, PublicImageStatusEnum, Ratings
from app.services.ratings_service import RatingImageNotFoundError, RatingsService


def build_rating(*, image_id, user_id, rating_value, rating_id=None) -> Ratings:
    return Ratings.model_validate(
        {
            "id": rating_id or uuid4(),
            "image_id": image_id,
            "user_id": user_id,
            "rating_value": rating_value,
            "comment": None,
            "created_at": datetime(2025, 1, 1, 0, 0, 0),
            "updated_at": datetime(2025, 1, 1, 0, 0, 0),
        }
    )


class TestRatingsService:
    @pytest.fixture
    def mock_ratings_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_images_repo(self):
        return AsyncMock()

    @pytest.fixture
    def ratings_service(self, mock_ratings_repo, mock_images_repo) -> RatingsService:
        return RatingsService(
            ratings_repo=mock_ratings_repo,
            images_repo=mock_images_repo,
        )

    @pytest.mark.asyncio
    async def test_new_rating_creates_row_and_updates_aggregates(
        self,
        ratings_service: RatingsService,
        mock_ratings_repo,
        mock_images_repo,
        sample_image,
        sample_user,
    ):
        image = Images.model_validate(sample_image)
        created_rating = build_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=4,
        )
        updated_image = Images.model_validate(
            {
                **sample_image,
                "average_human_rating": Decimal("4.00"),
                "total_ratings": 1,
            }
        )

        mock_images_repo.get_by_id.return_value = image
        mock_ratings_repo.get_by_image_and_user.return_value = None
        mock_ratings_repo.insert.return_value = created_rating
        mock_ratings_repo.get_image_stats.return_value = (Decimal("4.00"), 1)
        mock_images_repo.update.return_value = updated_image

        result = await ratings_service.create_or_update_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=4,
        )

        assert result.image_id == image.id
        assert result.rating_value == 4
        assert result.average_human_rating == 4.0
        assert result.total_ratings == 1
        mock_ratings_repo.insert.assert_awaited_once()
        mock_ratings_repo.update.assert_not_awaited()
        image_update = mock_images_repo.update.await_args.args[1]
        assert image_update.average_human_rating == Decimal("4.00")
        assert image_update.total_ratings == 1
        assert image_update.status == image.status

    @pytest.mark.asyncio
    async def test_second_rating_updates_instead_of_inserting(
        self,
        ratings_service: RatingsService,
        mock_ratings_repo,
        mock_images_repo,
        sample_image,
        sample_user,
    ):
        image = Images.model_validate(
            {
                **sample_image,
                "status": PublicImageStatusEnum.IN_RATING.value,
            }
        )
        existing_rating = build_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=2,
        )
        updated_rating = build_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=5,
            rating_id=existing_rating.id,
        )
        updated_image = Images.model_validate(
            {
                **sample_image,
                "status": PublicImageStatusEnum.IN_RATING.value,
                "average_human_rating": Decimal("4.50"),
                "total_ratings": 2,
            }
        )

        mock_images_repo.get_by_id.return_value = image
        mock_ratings_repo.get_by_image_and_user.return_value = existing_rating
        mock_ratings_repo.update.return_value = updated_rating
        mock_ratings_repo.get_image_stats.return_value = (Decimal("4.50"), 2)
        mock_images_repo.update.return_value = updated_image

        result = await ratings_service.create_or_update_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=5,
        )

        assert result.rating_value == 5
        assert result.average_human_rating == 4.5
        assert result.total_ratings == 2
        mock_ratings_repo.insert.assert_not_awaited()
        mock_ratings_repo.update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_clip_passed_image_becomes_in_rating(
        self,
        ratings_service: RatingsService,
        mock_ratings_repo,
        mock_images_repo,
        sample_image,
        sample_user,
    ):
        image = Images.model_validate(
            {
                **sample_image,
                "status": PublicImageStatusEnum.CLIP_PASSED.value,
            }
        )
        created_rating = build_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=3,
        )
        updated_image = Images.model_validate(
            {
                **sample_image,
                "status": PublicImageStatusEnum.IN_RATING.value,
                "average_human_rating": Decimal("3.00"),
                "total_ratings": 1,
            }
        )

        mock_images_repo.get_by_id.return_value = image
        mock_ratings_repo.get_by_image_and_user.return_value = None
        mock_ratings_repo.insert.return_value = created_rating
        mock_ratings_repo.get_image_stats.return_value = (Decimal("3.00"), 1)
        mock_images_repo.update.return_value = updated_image

        await ratings_service.create_or_update_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=3,
        )

        image_update = mock_images_repo.update.await_args.args[1]
        assert image_update.status == PublicImageStatusEnum.IN_RATING

    @pytest.mark.asyncio
    async def test_approved_image_keeps_status(
        self,
        ratings_service: RatingsService,
        mock_ratings_repo,
        mock_images_repo,
        sample_image,
        sample_user,
    ):
        image = Images.model_validate(
            {
                **sample_image,
                "status": PublicImageStatusEnum.APPROVED.value,
            }
        )
        created_rating = build_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=5,
        )
        updated_image = Images.model_validate(
            {
                **sample_image,
                "status": PublicImageStatusEnum.APPROVED.value,
                "average_human_rating": Decimal("5.00"),
                "total_ratings": 1,
            }
        )

        mock_images_repo.get_by_id.return_value = image
        mock_ratings_repo.get_by_image_and_user.return_value = None
        mock_ratings_repo.insert.return_value = created_rating
        mock_ratings_repo.get_image_stats.return_value = (Decimal("5.00"), 1)
        mock_images_repo.update.return_value = updated_image

        await ratings_service.create_or_update_rating(
            image_id=image.id,
            user_id=sample_user["id"],
            rating_value=5,
        )

        image_update = mock_images_repo.update.await_args.args[1]
        assert image_update.status == PublicImageStatusEnum.APPROVED

    @pytest.mark.asyncio
    async def test_missing_image_raises_not_found(
        self,
        ratings_service: RatingsService,
        mock_images_repo,
        sample_user,
    ):
        image_id = uuid4()
        mock_images_repo.get_by_id.return_value = None

        with pytest.raises(RatingImageNotFoundError):
            await ratings_service.create_or_update_rating(
                image_id=image_id,
                user_id=sample_user["id"],
                rating_value=4,
            )
