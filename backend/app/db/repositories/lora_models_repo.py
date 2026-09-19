"""Abstract repository for the lora_models table."""

from abc import ABC, abstractmethod
from typing import Optional, List

from pydantic import UUID4

from app.models.lora_models_model import LoraModels, LoraModelsInsert, LoraModelsUpdate


class LoraModelsRepository(ABC):
    """CRUD and visibility queries for LoRA models."""

    @abstractmethod
    async def get_by_id(self, id: UUID4) -> Optional[LoraModels]:
        """Get a LoRA model by ID"""
        pass

    @abstractmethod
    async def get_all_public_active(self) -> List[LoraModels]:
        """Get all public and active LoRA models"""
        pass

    @abstractmethod
    async def get_by_user(self, user_id: UUID4) -> List[LoraModels]:
        """Get all LoRA models owned by a user"""
        pass

    @abstractmethod
    async def get_available_for_user(self, user_id: UUID4) -> List[LoraModels]:
        """Get all models available to a user (public + user's own)"""
        pass

    @abstractmethod
    async def insert(self, model: LoraModelsInsert) -> Optional[LoraModels]:
        """Insert a new LoRA model"""
        pass

    @abstractmethod
    async def update(self, id: UUID4, model: LoraModelsUpdate) -> Optional[LoraModels]:
        """Update an existing LoRA model"""
        pass

    @abstractmethod
    async def delete(self, id: UUID4) -> bool:
        """Delete a LoRA model by ID"""
        pass

    @abstractmethod
    async def get_system_default(self) -> Optional[LoraModels]:
        """Get the system default LoRA model"""
        pass
