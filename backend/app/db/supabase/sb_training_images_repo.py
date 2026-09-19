"""Supabase repository for the training_images child table.

Insert-only plus a per-job listing; there is no ABC for this thin repo.
"""

from logging import getLogger
from typing import Optional, List

from pydantic import UUID4, ValidationError

from app.db.session import supabase
from app.models.training_images_model import TrainingImages, TrainingImagesInsert

logger = getLogger(__name__)


class SupabaseTrainingImagesRepository:
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "training_images"

    async def insert(self, payload: TrainingImagesInsert) -> Optional[TrainingImages]:
        response = (
            self.client.table(self.table_name)
            .insert(payload.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Insert into training_images returned no data")
            return None

        try:
            return TrainingImages.model_validate(response.data[0])
        except ValidationError as exc:
            logger.error("Failed to validate training image record: %s", exc)
            return None

    async def get_by_training_job(self, training_job_id: UUID4) -> List[TrainingImages]:
        """All training images attached to a job, oldest first."""
        response = (
            self.client.table(self.table_name)
            .select("*")
            .eq("training_job_id", str(training_job_id))
            .order("created_at")
            .execute()
        )

        if not response.data:
            return []

        images: List[TrainingImages] = []
        for row in response.data:
            try:
                images.append(TrainingImages.model_validate(row))
            except ValidationError as exc:
                logger.error("Failed to validate training image record: %s", exc)

        return images
