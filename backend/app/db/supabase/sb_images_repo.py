"""Supabase implementation of ImagesRepository (the `images` base table)."""

from __future__ import annotations

from logging import getLogger
from typing import Optional, List

from pydantic import ValidationError, UUID4

from app.db.repositories.images_repo import ImagesRepository
from app.db.session import supabase
from app.models.enum_types import PublicImageStatusEnum
from app.models.images_model import Images, ImagesInsert, ImagesUpdate

logger = getLogger(__name__)


def _describe_status(
    status: Optional[PublicImageStatusEnum | list[PublicImageStatusEnum]],
) -> str:
    """Render a status filter for log lines."""
    if isinstance(status, list):
        return str([item.value for item in status])
    if status is not None:
        return status.value
    return "any"


class SupabaseImagesRepository(ImagesRepository):
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "images"

    async def get_by_id(self, id: UUID4) -> Optional[Images]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("id", id)
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info("No image found with id: %s", id)
            return None

        try:
            return Images.model_validate(response.data)
        except ValidationError as e:
            logger.error(
                "Error validating image model: %s for data: %s", e, response.data
            )
            return None

    async def insert(self, images: ImagesInsert) -> Optional[Images]:
        response = (
            self.client.table(self.table_name)
            .insert(images.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert operation returned no data")
            return None

        try:
            return Images.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating inserted image model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def update(self, id: UUID4, images: ImagesUpdate) -> Optional[Images]:
        response = (
            self.client.table(self.table_name)
            .update(images.model_dump(exclude_none=True, mode="json"))
            .eq("id", id)
            .execute()
        )

        if not response.data:
            logger.warning("No image found to update with id: %s", id)
            return None
        try:
            return Images.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating updated image model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def delete(self, id: UUID4) -> bool:
        """Delete an image by ID. Returns True if a row was deleted."""
        response = self.client.table(self.table_name).delete().eq("id", id).execute()

        return bool(response.data)

    async def get_images_for_species_id(
        self,
        species_id: int,
        status: Optional[PublicImageStatusEnum | list[PublicImageStatusEnum]] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Images]:
        """Get images for a species with optional status filter and server-side
        pagination. `status` may be a single enum or a list (matched with IN)."""
        query = (
            self.client.table(self.table_name).select("*").eq("species_id", species_id)
        )

        if isinstance(status, list) and status:
            query = query.in_("status", [item.value for item in status])
        elif status is not None:
            query = query.eq("status", status.value)

        query = query.range(offset, offset + limit - 1)

        response = query.execute()

        if not response.data:
            logger.info(
                "No images found for species_id: %s, status: %s, offset: %s, limit: %s",
                species_id,
                _describe_status(status),
                offset,
                limit,
            )
            return []

        images = []
        for item in response.data:
            try:
                images.append(Images.model_validate(item))
            except ValidationError as e:
                logger.error("Error validating image model: %s for data: %s", e, item)

        logger.info(
            "Returned %d images for species_id: %s, status: %s",
            len(images),
            species_id,
            _describe_status(status),
        )
        return images
