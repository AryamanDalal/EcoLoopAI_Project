"""Abstract repository for the whale_species table (integer primary key)."""

from abc import ABC, abstractmethod
from typing import Optional

from app.models.whale_species_model import (
    WhaleSpecies,
    WhaleSpeciesInsert,
    WhaleSpeciesUpdate,
)


class WhaleSpeciesRepository(ABC):
    """CRUD plus lookup by common name."""

    @abstractmethod
    async def get_by_id(self, id: int) -> Optional[WhaleSpecies]:
        pass

    @abstractmethod
    async def insert(self, whale_species: WhaleSpeciesInsert) -> Optional[WhaleSpecies]:
        pass

    @abstractmethod
    async def update(
        self, species_id: int, species: WhaleSpeciesUpdate
    ) -> Optional[WhaleSpecies]:
        pass

    @abstractmethod
    async def delete(self, species_id: int) -> bool:
        pass

    @abstractmethod
    async def get_by_name(self, common_name: str) -> Optional[WhaleSpecies]:
        """Exact (case-sensitive) match on common_name."""
        pass
