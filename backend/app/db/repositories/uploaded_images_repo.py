"""Abstract repository for the uploaded_images table (keyed by images.id).

Only `insert` is part of the contract: uploaded-image metadata is written once
at upload time and read through the parent `images` row, so no implementation
has ever needed get/update/delete.
"""

from abc import ABC, abstractmethod
from typing import Optional

from app.models.uploaded_images_model import UploadedImages, UploadedImagesInsert


class UploadedImagesRepository(ABC):
    """Insert-only contract for uploaded-image metadata rows."""

    @abstractmethod
    async def insert(
        self, uploaded_image: UploadedImagesInsert
    ) -> Optional[UploadedImages]:
        pass
