"""Supabase implementation of GeneratedImagesRepository.

Rows are keyed by `image_id`, the id of the parent `images` row.
"""

from __future__ import annotations

from logging import getLogger
from typing import Optional

from pydantic import ValidationError, UUID4

from app.db.repositories.generated_images_repo import GeneratedImagesRepository
from app.db.session import supabase
from app.models.generated_images_model import (
    GeneratedImages,
    GeneratedImagesInsert,
    GeneratedImagesUpdate,
)

logger = getLogger(__name__)


class SupabaseGeneratedImagesRepository(GeneratedImagesRepository):
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "generated_images"

    async def get_by_id(self, image_id: UUID4) -> Optional[GeneratedImages]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("image_id", image_id)
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info("No generated image found with image_id: %s", image_id)
            return None

        try:
            return GeneratedImages.model_validate(response.data)
        except ValidationError as e:
            logger.error(
                "Error validating generated image model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def insert(self, images: GeneratedImagesInsert) -> Optional[GeneratedImages]:
        response = (
            self.client.table(self.table_name)
            .insert(images.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert operation returned no data")
            return None

        try:
            return GeneratedImages.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating inserted generated image model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def update(
        self, image_id: UUID4, images: GeneratedImagesUpdate
    ) -> Optional[GeneratedImages]:
        response = (
            self.client.table(self.table_name)
            .update(images.model_dump(exclude_none=True, mode="json"))
            .eq("image_id", image_id)
            .execute()
        )

        if not response.data:
            logger.warning("No image found to update with image_id: %s", image_id)
            return None
        try:
            return GeneratedImages.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating updated generated image model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def delete(self, image_id: UUID4) -> bool:
        """Delete by image_id. Returns True if a row was deleted."""
        response = (
            self.client.table(self.table_name)
            .delete()
            .eq("image_id", image_id)
            .execute()
        )

        return bool(response.data)
