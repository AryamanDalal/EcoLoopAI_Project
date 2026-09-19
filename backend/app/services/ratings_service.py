"""Human ratings of images and the per-image aggregates derived from them.

Rating a ``CLIP_PASSED`` image moves it to ``IN_RATING``; other statuses are
left unchanged so approval/rejection decisions are never undone by a rating.
"""

from __future__ import annotations

from dataclasses import dataclass
from logging import getLogger
from typing import Optional
from uuid import UUID
from collections.abc import Sequence

from app.db.supabase import SupabaseImagesRepository, SupabaseRatingsRepository
from app.models.enum_types import PublicImageStatusEnum
from app.models.images_model import ImagesUpdate
from app.models.ratings_model import RatingsInsert, RatingsUpdate

logger = getLogger(__name__)


class RatingImageNotFoundError(ValueError):
    """Raised when a requested image cannot be rated because it does not exist."""


@dataclass
class RatingResult:
    image_id: UUID
    rating_value: int
    average_human_rating: float
    total_ratings: int


class RatingsService:
    """Upserts one rating per (image, user) and refreshes the image's aggregates."""

    def __init__(
        self,
        ratings_repo: Optional[SupabaseRatingsRepository] = None,
        images_repo: Optional[SupabaseImagesRepository] = None,
    ):
        self.ratings_repo = ratings_repo or SupabaseRatingsRepository()
        self.images_repo = images_repo or SupabaseImagesRepository()

    async def create_or_update_rating(
        self, image_id: UUID, user_id: UUID, rating_value: int
    ) -> RatingResult:
        image = await self.images_repo.get_by_id(image_id)
        if not image:
            raise RatingImageNotFoundError(f"Image with ID {image_id} not found")

        existing_rating = await self.ratings_repo.get_by_image_and_user(
            image_id,
            user_id,
        )
        if existing_rating:
            persisted_rating = await self.ratings_repo.update(
                existing_rating.id,
                RatingsUpdate(rating_value=rating_value),
            )
        else:
            persisted_rating = await self.ratings_repo.insert(
                RatingsInsert(
                    image_id=image_id,
                    user_id=user_id,
                    rating_value=rating_value,
                )
            )

        if not persisted_rating:
            raise RuntimeError("Failed to persist rating")

        average_human_rating, total_ratings = await self.ratings_repo.get_image_stats(
            image_id
        )
        if average_human_rating is None or total_ratings < 1:
            raise RuntimeError("Failed to recompute rating aggregates")

        next_status = (
            PublicImageStatusEnum.IN_RATING
            if image.status == PublicImageStatusEnum.CLIP_PASSED
            else image.status
        )

        updated_image = await self.images_repo.update(
            image_id,
            ImagesUpdate(
                average_human_rating=average_human_rating,
                total_ratings=total_ratings,
                status=next_status,
            ),
        )
        if not updated_image:
            raise RuntimeError("Failed to update image aggregates")

        logger.info(
            "Saved rating for image_id=%s user_id=%s value=%s avg=%s total=%s",
            image_id,
            user_id,
            persisted_rating.rating_value,
            average_human_rating,
            total_ratings,
        )

        return RatingResult(
            image_id=image_id,
            rating_value=persisted_rating.rating_value,
            average_human_rating=float(average_human_rating),
            total_ratings=total_ratings,
        )

    async def get_user_ratings(
        self, user_id: UUID, image_ids: Sequence[UUID]
    ) -> dict[str, int]:
        """Return {image_id: rating_value} for the user's ratings on the given images."""
        return await self.ratings_repo.get_user_ratings_for_images(
            user_id, list(image_ids)
        )
