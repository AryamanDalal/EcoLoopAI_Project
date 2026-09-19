"""Abstract repository for the generated_images table (keyed by images.id)."""

from abc import ABC, abstractmethod
from typing import Optional

from pydantic import UUID4

from app.models.generated_images_model import (
    GeneratedImages,
    GeneratedImagesInsert,
    GeneratedImagesUpdate,
)


class GeneratedImagesRepository(ABC):
    """CRUD contract for generated-image metadata rows."""

    @abstractmethod
    async def get_by_id(self, image_id: UUID4) -> Optional[GeneratedImages]:
        pass

    @abstractmethod
    async def insert(self, images: GeneratedImagesInsert) -> Optional[GeneratedImages]:
        pass

    @abstractmethod
    async def update(
        self, image_id: UUID4, images: GeneratedImagesUpdate
    ) -> Optional[GeneratedImages]:
        pass

    @abstractmethod
    async def delete(self, image_id: UUID4) -> bool:
        pass
