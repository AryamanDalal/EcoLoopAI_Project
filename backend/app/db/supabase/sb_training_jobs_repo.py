"""Supabase implementation of TrainingJobsRepository."""

from __future__ import annotations

from logging import getLogger
from typing import Optional, List

from pydantic import ValidationError, UUID4

from app.db.repositories.training_jobs_repo import TrainingJobsRepository
from app.db.session import supabase
from app.models.training_jobs_model import (
    TrainingJobs,
    TrainingJobsInsert,
    TrainingJobsUpdate,
)

logger = getLogger(__name__)


class SupabaseTrainingJobsRepository(TrainingJobsRepository):
    """PostgREST-backed training job repository."""

    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "training_jobs"

    @staticmethod
    def _validate_single(data: dict | None, what: str) -> Optional[TrainingJobs]:
        if not data:
            return None
        try:
            return TrainingJobs.model_validate(data)
        except ValidationError as e:
            logger.error("Error validating %s: %s for data: %s", what, e, data)
            return None

    async def get_by_id(self, id: UUID4) -> Optional[TrainingJobs]:
        """Get a training job by ID"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("id", str(id))
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info("No training job found with id: %s", id)
            return None

        return self._validate_single(response.data, "training job")

    async def get_by_replicate_id(
        self, replicate_training_id: str
    ) -> Optional[TrainingJobs]:
        """Get a training job by Replicate training ID"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("replicate_training_id", replicate_training_id)
            .maybe_single()
            .execute()
        )

        if response is None or not response.data:
            logger.info(
                "No training job found with replicate_training_id: %s",
                replicate_training_id,
            )
            return None

        return self._validate_single(response.data, "training job")

    async def get_by_user(self, user_id: UUID4, limit: int = 50) -> List[TrainingJobs]:
        """Get all training jobs for a user, ordered by created_at desc"""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("user_id", str(user_id))
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )

        jobs = []
        for item in response.data or []:
            job = self._validate_single(item, "training job")
            if job is not None:
                jobs.append(job)
        return jobs

    async def insert(self, job: TrainingJobsInsert) -> Optional[TrainingJobs]:
        """Insert a new training job"""
        response = (
            self.client.table(self.table_name)
            .insert(job.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert operation returned no data")
            return None

        return self._validate_single(response.data[0], "inserted training job")

    async def update(
        self, id: UUID4, job: TrainingJobsUpdate
    ) -> Optional[TrainingJobs]:
        """Update an existing training job"""
        response = (
            self.client.table(self.table_name)
            .update(job.model_dump(exclude_none=True, mode="json"))
            .eq("id", str(id))
            .execute()
        )

        if not response.data:
            logger.warning("No training job found to update with id: %s", id)
            return None

        return self._validate_single(response.data[0], "updated training job")

    async def delete(self, id: UUID4) -> bool:
        """Delete a training job by ID"""
        response = (
            self.client.table(self.table_name).delete().eq("id", str(id)).execute()
        )

        return bool(response.data)
