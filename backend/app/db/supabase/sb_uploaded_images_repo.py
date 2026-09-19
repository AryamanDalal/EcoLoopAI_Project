"""Supabase implementation of UploadedImagesRepository (insert-only)."""

from logging import getLogger
from typing import Optional

from pydantic import ValidationError

from app.db.repositories.uploaded_images_repo import UploadedImagesRepository
from app.db.session import supabase
from app.models.uploaded_images_model import UploadedImages, UploadedImagesInsert

logger = getLogger(__name__)


class SupabaseUploadedImagesRepository(UploadedImagesRepository):
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "uploaded_images"

    async def insert(
        self, uploaded_image: UploadedImagesInsert
    ) -> Optional[UploadedImages]:
        response = (
            self.client.table(self.table_name)
            .insert(uploaded_image.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert into uploaded_images returned no data")
            return None

        try:
            return UploadedImages.model_validate(response.data[0])
        except ValidationError as exc:
            logger.error("Failed to validate uploaded image record: %s", exc)
            return None
