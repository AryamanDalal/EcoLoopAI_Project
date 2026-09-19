"""Abstract repository for the training_jobs table."""

from abc import ABC, abstractmethod
from typing import Optional, List

from pydantic import UUID4

from app.models.training_jobs_model import (
    TrainingJobs,
    TrainingJobsInsert,
    TrainingJobsUpdate,
)


class TrainingJobsRepository(ABC):
    """CRUD and lookup queries for LoRA training jobs."""

    @abstractmethod
    async def get_by_id(self, id: UUID4) -> Optional[TrainingJobs]:
        """Get a training job by ID"""
        pass

    @abstractmethod
    async def get_by_replicate_id(
        self, replicate_training_id: str
    ) -> Optional[TrainingJobs]:
        """Get a training job by Replicate training ID"""
        pass

    @abstractmethod
    async def get_by_user(self, user_id: UUID4, limit: int = 50) -> List[TrainingJobs]:
        """Get all training jobs for a user, ordered by created_at desc"""
        pass

    @abstractmethod
    async def insert(self, job: TrainingJobsInsert) -> Optional[TrainingJobs]:
        """Insert a new training job"""
        pass

    @abstractmethod
    async def update(
        self, id: UUID4, job: TrainingJobsUpdate
    ) -> Optional[TrainingJobs]:
        """Update an existing training job"""
        pass

    @abstractmethod
    async def delete(self, id: UUID4) -> bool:
        """Delete a training job by ID"""
        pass
