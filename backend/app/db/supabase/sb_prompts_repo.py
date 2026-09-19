"""Supabase implementation of PromptsRepository."""

from __future__ import annotations

from logging import getLogger
from typing import Optional

from pydantic import ValidationError, UUID4

from app.db.repositories.prompts_repo import PromptsRepository
from app.db.session import supabase
from app.models.prompts_model import (
    Prompts,
    PromptsInsert,
    PromptsUpdate,
)

logger = getLogger(__name__)


class SupabasePromptsRepository(PromptsRepository):
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "prompts"

    async def get_by_id(self, id: UUID4) -> Optional[Prompts]:
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("id", id)
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info("No prompt found with id: %s", id)
            return None

        try:
            return Prompts.model_validate(response.data)
        except ValidationError as e:
            logger.error(
                "Error validating prompt model: %s for data: %s", e, response.data
            )
            return None

    async def insert(self, prompts: PromptsInsert) -> Optional[Prompts]:
        response = (
            self.client.table(self.table_name)
            .insert(prompts.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert operation returned no data")
            return None

        try:
            return Prompts.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating inserted prompt model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def update(self, id: UUID4, prompts: PromptsUpdate) -> Optional[Prompts]:
        response = (
            self.client.table(self.table_name)
            .update(prompts.model_dump(exclude_none=True, mode="json"))
            .eq("id", id)
            .execute()
        )

        if not response.data:
            logger.warning("No prompt found to update with id: %s", id)
            return None
        try:
            return Prompts.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating updated prompt model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def delete(self, id: UUID4) -> bool:
        """Delete a prompt by id. Returns True if a row was deleted."""
        response = self.client.table(self.table_name).delete().eq("id", id).execute()

        return bool(response.data)
