"""Supabase implementation of LoraModelsRepository."""

from __future__ import annotations

from logging import getLogger
from typing import Optional, List

from pydantic import ValidationError, UUID4

from app.db.repositories.lora_models_repo import LoraModelsRepository
from app.db.session import supabase
from app.models.lora_models_model import LoraModels, LoraModelsInsert, LoraModelsUpdate

logger = getLogger(__name__)


class SupabaseLoraModelsRepository(LoraModelsRepository):
    """PostgREST-backed LoRA model repository."""

    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "lora_models"

    @staticmethod
    def _validate_rows(rows: list[dict]) -> List[LoraModels]:
        """Validate rows one by one so a single bad row doesn't hide the rest."""
        models = []
        for item in rows:
            try:
                models.append(LoraModels.model_validate(item))
            except ValidationError as e:
                logger.error("Error validating LoRA model: %s for data: %s", e, item)
        return models

    async def get_by_id(self, id: UUID4) -> Optional[LoraModels]:
        """Get a LoRA model by ID"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("id", str(id))
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info("No LoRA model found with id: %s", id)
            return None

        try:
            return LoraModels.model_validate(response.data)
        except ValidationError as e:
            logger.error(
                "Error validating LoRA model: %s for data: %s", e, response.data
            )
            return None

    async def get_all_public_active(self) -> List[LoraModels]:
        """Get all public and active LoRA models"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("is_public", True)
            .eq("is_active", True)
            .order("created_at", desc=True)
            .execute()
        )

        return self._validate_rows(response.data or [])

    async def get_by_user(self, user_id: UUID4) -> List[LoraModels]:
        """Get all LoRA models owned by a user"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("user_id", str(user_id))
            .order("created_at", desc=True)
            .execute()
        )

        return self._validate_rows(response.data or [])

    async def get_available_for_user(self, user_id: UUID4) -> List[LoraModels]:
        """Get all active models a user may generate with: every public one
        plus the user's own (even if private), newest first, deduplicated."""
        public_response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("is_public", True)
            .eq("is_active", True)
            .execute()
        )

        user_response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("user_id", str(user_id))
            .eq("is_active", True)
            .execute()
        )

        seen_ids = set()
        rows = []
        for item in (public_response.data or []) + (user_response.data or []):
            item_id = item.get("id")
            if item_id in seen_ids:
                continue
            seen_ids.add(item_id)
            rows.append(item)

        models = self._validate_rows(rows)
        models.sort(key=lambda m: m.created_at, reverse=True)
        return models

    async def insert(self, model: LoraModelsInsert) -> Optional[LoraModels]:
        """Insert a new LoRA model"""
        response = (
            self.client.table(self.table_name)
            .insert(model.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert operation returned no data")
            return None

        try:
            return LoraModels.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating inserted LoRA model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def update(self, id: UUID4, model: LoraModelsUpdate) -> Optional[LoraModels]:
        """Update an existing LoRA model"""
        response = (
            self.client.table(self.table_name)
            .update(model.model_dump(exclude_none=True, mode="json"))
            .eq("id", str(id))
            .execute()
        )

        if not response.data:
            logger.warning("No LoRA model found to update with id: %s", id)
            return None

        try:
            return LoraModels.model_validate(response.data[0])
        except ValidationError as e:
            logger.error(
                "Error validating updated LoRA model: %s for data: %s",
                e,
                response.data,
            )
            return None

    async def delete(self, id: UUID4) -> bool:
        """Delete a LoRA model by ID"""
        response = (
            self.client.table(self.table_name).delete().eq("id", str(id)).execute()
        )

        return bool(response.data)

    async def get_system_default(self) -> Optional[LoraModels]:
        """Get the system default LoRA model"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("source_type", "system_default")
            .eq("is_active", True)
            .limit(1)
            .execute()
        )

        if not response.data:
            logger.info("No system default LoRA model found")
            return None

        try:
            return LoraModels.model_validate(response.data[0])
        except ValidationError as e:
            logger.error("Error validating system default LoRA model: %s", e)
            return None
