"""Supabase implementation of RatingsRepository.

Aggregates (`get_image_stats`) are computed client-side from the fetched
rating_value column rather than via an RPC, which keeps the schema free of
custom SQL functions at the cost of one round trip per image.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from logging import getLogger
from typing import Optional

from pydantic import UUID4, ValidationError

from app.db.repositories.ratings_repo import RatingsRepository
from app.db.session import supabase
from app.models.ratings_model import Ratings, RatingsInsert, RatingsUpdate

logger = getLogger(__name__)


class SupabaseRatingsRepository(RatingsRepository):
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "ratings"

    async def get_by_id(self, id: UUID4) -> Optional[Ratings]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("id", id)
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info("No rating found with id: %s", id)
            return None

        try:
            return Ratings.model_validate(response.data)
        except ValidationError as exc:
            logger.error(
                "Error validating rating model: %s for data: %s",
                exc,
                response.data,
            )
            return None

    async def insert(self, rating: RatingsInsert) -> Optional[Ratings]:
        response = (
            self.client.table(self.table_name)
            .insert(rating.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert operation returned no rating data")
            return None

        try:
            return Ratings.model_validate(response.data[0])
        except ValidationError as exc:
            logger.error(
                "Error validating inserted rating model: %s for data: %s",
                exc,
                response.data,
            )
            return None

    async def update(self, id: UUID4, rating: RatingsUpdate) -> Optional[Ratings]:
        response = (
            self.client.table(self.table_name)
            .update(rating.model_dump(exclude_none=True, mode="json"))
            .eq("id", id)
            .execute()
        )

        if not response.data:
            logger.warning("No rating found to update with id: %s", id)
            return None

        try:
            return Ratings.model_validate(response.data[0])
        except ValidationError as exc:
            logger.error(
                "Error validating updated rating model: %s for data: %s",
                exc,
                response.data,
            )
            return None

    async def get_by_image_and_user(
        self, image_id: UUID4, user_id: UUID4
    ) -> Optional[Ratings]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("image_id", image_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )

        if not response.data:
            logger.info(
                "No rating found for image_id=%s user_id=%s",
                image_id,
                user_id,
            )
            return None

        try:
            return Ratings.model_validate(response.data[0])
        except ValidationError as exc:
            logger.error(
                "Error validating rating-by-image-user model: %s for data: %s",
                exc,
                response.data,
            )
            return None

    async def get_image_stats(self, image_id: UUID4) -> tuple[Optional[Decimal], int]:
        response = (
            self.client.table(self.table_name)
            .select("rating_value")
            .eq("image_id", image_id)
            .execute()
        )

        if not response.data:
            return (None, 0)

        rating_values = [
            int(item["rating_value"])
            for item in response.data
            if item.get("rating_value") is not None
        ]
        if not rating_values:
            return (None, 0)

        total = len(rating_values)
        average = (Decimal(sum(rating_values)) / Decimal(total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return (average, total)

    async def get_user_ratings_for_images(
        self, user_id: UUID4, image_ids: list[UUID4]
    ) -> dict[str, int]:
        """Return {image_id: rating_value} for the given user and image IDs."""
        if not image_ids:
            return {}

        str_ids = [str(iid) for iid in image_ids]
        response = (
            self.client.table(self.table_name)
            .select("image_id, rating_value")
            .eq("user_id", str(user_id))
            .in_("image_id", str_ids)
            .execute()
        )

        if not response.data:
            return {}

        return {
            row["image_id"]: int(row["rating_value"])
            for row in response.data
            if row.get("rating_value") is not None
        }

    async def delete(self, id: UUID4) -> bool:
        response = self.client.table(self.table_name).delete().eq("id", id).execute()
        return bool(response.data)
