"""Abstract repository for the images table (the polymorphic base row)."""

from abc import ABC, abstractmethod
from typing import Optional, List

from pydantic import UUID4

from app.models.images_model import Images, ImagesInsert, ImagesUpdate
from app.models.enum_types import PublicImageStatusEnum


class ImagesRepository(ABC):
    """CRUD plus species listing for image rows."""

    @abstractmethod
    async def get_by_id(self, id: UUID4) -> Optional[Images]:
        pass

    @abstractmethod
    async def insert(self, images: ImagesInsert) -> Optional[Images]:
        pass

    @abstractmethod
    async def update(self, id: UUID4, images: ImagesUpdate) -> Optional[Images]:
        pass

    @abstractmethod
    async def delete(self, id: UUID4) -> bool:
        pass

    @abstractmethod
    async def get_images_for_species_id(
        self,
        species_id: int,
        status: Optional[PublicImageStatusEnum | list[PublicImageStatusEnum]] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Images]:
        pass
