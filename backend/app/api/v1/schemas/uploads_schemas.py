"""Response schema for community image uploads."""

from uuid import UUID

from pydantic import BaseModel

from app.models.enum_types import PublicImageStatusEnum


class UploadResponse(BaseModel):
    image_id: UUID
    public_url: str
    status: PublicImageStatusEnum
    clip_score: float | None = None
    message: str
