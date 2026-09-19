"""Abstract repository for the ratings table."""

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional

from pydantic import UUID4

from app.models.ratings_model import Ratings, RatingsInsert, RatingsUpdate


class RatingsRepository(ABC):
    """CRUD plus the aggregate/lookup queries the ratings service needs."""

    @abstractmethod
    async def get_by_id(self, id: UUID4) -> Optional[Ratings]:
        pass

    @abstractmethod
    async def insert(self, rating: RatingsInsert) -> Optional[Ratings]:
        pass

    @abstractmethod
    async def update(self, id: UUID4, rating: RatingsUpdate) -> Optional[Ratings]:
        pass

    @abstractmethod
    async def get_by_image_and_user(
        self, image_id: UUID4, user_id: UUID4
    ) -> Optional[Ratings]:
        pass

    @abstractmethod
    async def get_image_stats(self, image_id: UUID4) -> tuple[Optional[Decimal], int]:
        """Return (average rating, rating count) for an image."""
        pass

    @abstractmethod
    async def get_user_ratings_for_images(
        self, user_id: UUID4, image_ids: list[UUID4]
    ) -> dict[str, int]:
        """Return {image_id: rating_value} for the given user and image IDs."""
        pass

    @abstractmethod
    async def delete(self, id: UUID4) -> bool:
        pass
