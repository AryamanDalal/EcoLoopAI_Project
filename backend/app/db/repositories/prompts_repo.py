"""Abstract repository for the prompts table."""

from abc import ABC, abstractmethod
from typing import Optional

from pydantic import UUID4

from app.models.prompts_model import Prompts, PromptsInsert, PromptsUpdate


class PromptsRepository(ABC):
    """CRUD contract for prompt rows."""

    @abstractmethod
    async def get_by_id(self, id: UUID4) -> Optional[Prompts]:
        pass

    @abstractmethod
    async def insert(self, prompts: PromptsInsert) -> Optional[Prompts]:
        pass

    @abstractmethod
    async def update(self, id: UUID4, prompts: PromptsUpdate) -> Optional[Prompts]:
        pass

    @abstractmethod
    async def delete(self, id: UUID4) -> bool:
        pass
