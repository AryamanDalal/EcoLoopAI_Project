"""Supabase implementation of WhaleSpeciesRepository.

`whale_species` uses an integer SERIAL primary key (the seed data relies on
ids 1..6), unlike the UUID-keyed tables handled by the other repositories.
"""

from logging import getLogger
from typing import Optional

from pydantic import ValidationError

from app.db.repositories.whale_species_repo import WhaleSpeciesRepository
from app.db.session import supabase
from app.models.whale_species_model import (
    WhaleSpecies,
    WhaleSpeciesInsert,
    WhaleSpeciesUpdate,
)

logger = getLogger(__name__)


class SupabaseWhaleSpeciesRepository(WhaleSpeciesRepository):
    """PostgREST-backed whale species repository."""

    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "whale_species"

    @staticmethod
    def _validate(row: dict, context: str) -> Optional[WhaleSpecies]:
        try:
            return WhaleSpecies.model_validate(row)
        except ValidationError as e:
            logger.error(
                "Error validating whale species model (%s): %s for data: %s",
                context,
                e,
                row,
            )
            return None

    async def get_by_id(self, id: int) -> Optional[WhaleSpecies]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("id", id)
            .maybe_single()
            .execute()
        )
        if response is None or not response.data:
            logger.info("No whale species found with id: %s", id)
            return None
        return self._validate(response.data, "get_by_id")

    async def update(
        self, species_id: int, species: WhaleSpeciesUpdate
    ) -> Optional[WhaleSpecies]:
        # PostgREST returns the updated rows by default; the update builder has
        # no .select(), so the representation comes back from .execute() directly.
        response = (
            self.client.table(self.table_name)
            .update(species.model_dump(exclude_none=True, mode="json"))
            .eq("id", species_id)
            .execute()
        )
        rows = response.data or []
        if not rows:
            logger.warning("No whale species updated for id: %s", species_id)
            return None
        return self._validate(rows[0], "update")

    async def insert(self, whale_species: WhaleSpeciesInsert) -> Optional[WhaleSpecies]:
        response = (
            self.client.table(self.table_name)
            .insert(whale_species.model_dump(exclude_none=True, mode="json"))
            .execute()
        )
        if not response.data:
            logger.error("Insert into whale_species returned no data")
            return None
        return self._validate(response.data[0], "insert")

    async def delete(self, species_id: int) -> bool:
        response = (
            self.client.table(self.table_name).delete().eq("id", species_id).execute()
        )

        return bool(response.data)

    async def get_by_name(self, common_name: str) -> Optional[WhaleSpecies]:
        """Get a whale species by exact (case-sensitive) common name,
        e.g. "Humpback Whale"."""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("common_name", common_name)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        if not rows:
            logger.info("No whale species found with common_name: %s", common_name)
            return None
        return self._validate(rows[0], "get_by_name")
