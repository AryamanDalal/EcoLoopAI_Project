"""Pydantic schemas for the `training_images` child table (image + caption)."""

from __future__ import annotations
from pydantic import Field, UUID4
from typing import TYPE_CHECKING
import datetime

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import Images


class TrainingImagesBaseSchema(CustomModel):

    # Primary Keys
    image_id: UUID4

    # Columns
    training_job_id: UUID4 | None = Field(default=None)
    original_filename: str | None = Field(default=None)
    caption: str | None = Field(default=None)
    created_at: datetime.datetime


class TrainingImages(TrainingImagesBaseSchema):
    """## TrainingImages Schema for Pydantic

    Operational class
    Inherits from TrainingImagesBaseSchema. Add any customization here.
    """

    # Foreign Keys
    image: Images | None = Field(default=None)


class TrainingImagesInsert(CustomModelInsert):

    # Primary Keys
    image_id: UUID4

    # Field properties:
    # training_job_id: nullable
    # original_filename: nullable
    # caption: nullable
    # created_at: has default value

    # Optional fields
    training_job_id: UUID4 | None = Field(default=None)
    original_filename: str | None = Field(default=None)
    caption: str | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)


class TrainingImagesUpdate(CustomModelUpdate):

    # Primary Keys
    image_id: UUID4 | None = Field(default=None)

    # Optional fields
    training_job_id: UUID4 | None = Field(default=None)
    original_filename: str | None = Field(default=None)
    caption: str | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
