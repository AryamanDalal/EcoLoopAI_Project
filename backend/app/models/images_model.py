"""Pydantic schemas for the `images` table, the polymorphic base row.

Every uploaded, generated or training image has one row here; the
type-specific metadata lives in the child tables (uploaded_images,
generated_images, training_images) keyed by this row's id.
"""

from __future__ import annotations
from decimal import Decimal
from pydantic import Field
from uuid import UUID
from typing import TYPE_CHECKING
import datetime

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate
from app.models.enum_types import PublicImageStatusEnum

if TYPE_CHECKING:
    from app.models import (
        WhaleSpecies,
        GeneratedImages,
        Ratings,
        TrainingImages,
        UploadedImages,
    )


class ImagesBaseSchema(CustomModel):

    # pk
    id: UUID

    # Columns
    approved_at: datetime.datetime | None = Field(default=None)
    approved_by: UUID | None = Field(default=None)
    approved_for_training: bool | None = Field(default=None)
    average_human_rating: Decimal | None = Field(default=None)
    clip_model_version: str | None = Field(default=None)
    clip_score: Decimal | None = Field(default=None)
    clip_scored_at: datetime.datetime | None = Field(default=None)
    composite_score: Decimal | None = Field(default=None)
    created_at: datetime.datetime
    deleted_at: datetime.datetime | None = Field(default=None)
    description: str | None = Field(default=None)
    file_format: str | None = Field(default=None)
    file_path: str
    file_size_bytes: int | None = Field(default=None)
    height: int | None = Field(default=None)
    image_type: str
    species_id: int | None = Field(default=None)
    status: PublicImageStatusEnum
    total_ratings: int | None = Field(default=None)
    updated_at: datetime.datetime
    user_id: UUID
    width: int | None = Field(default=None)


class Images(ImagesBaseSchema):
    """## Images Schema for Pydantic

    Operational class
    add any customization here.
    """

    # Foreign Keys
    whale_specy: WhaleSpecies | None = Field(default=None)
    generated_image: GeneratedImages | None = Field(default=None)
    rating: Ratings | None = Field(default=None)
    training_image: TrainingImages | None = Field(default=None)
    uploaded_image: UploadedImages | None = Field(default=None)


class ImagesInsert(CustomModelInsert):

    # pk
    id: UUID | None = Field(default=None)

    # Field properties:
    # approved_at: nullable
    # approved_by: nullable
    # approved_for_training: nullable, has default value
    # average_human_rating: nullable
    # clip_model_version: nullable
    # clip_score: nullable
    # clip_scored_at: nullable
    # composite_score: nullable
    # created_at: has default value
    # deleted_at: nullable
    # file_format: nullable
    # file_size_bytes: nullable
    # height: nullable
    # species_id: nullable
    # status: has default value
    # total_ratings: nullable, has default value
    # updated_at: has default value
    # width: nullable

    # Required fields
    file_path: str
    image_type: str
    user_id: UUID

    # Optional fields
    approved_at: datetime.datetime | None = Field(default=None)
    approved_by: UUID | None = Field(default=None)
    approved_for_training: bool | None = Field(default=None)
    average_human_rating: Decimal | None = Field(default=None)
    clip_model_version: str | None = Field(default=None)
    clip_score: Decimal | None = Field(default=None)
    clip_scored_at: datetime.datetime | None = Field(default=None)
    composite_score: Decimal | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    deleted_at: datetime.datetime | None = Field(default=None)
    description: str | None = Field(default=None)
    file_format: str | None = Field(default=None)
    file_size_bytes: int | None = Field(default=None)
    height: int | None = Field(default=None)
    species_id: int | None = Field(default=None)
    status: PublicImageStatusEnum | None = Field(default=None)
    total_ratings: int | None = Field(default=None)
    updated_at: datetime.datetime | None = Field(default=None)
    width: int | None = Field(default=None)


class ImagesUpdate(CustomModelUpdate):

    # pk
    id: UUID | None = Field(default=None)

    # Field properties:
    # approved_at: nullable
    # approved_by: nullable
    # approved_for_training: nullable, has default value
    # average_human_rating: nullable
    # clip_model_version: nullable
    # clip_score: nullable
    # clip_scored_at: nullable
    # composite_score: nullable
    # created_at: has default value
    # deleted_at: nullable
    # file_format: nullable
    # file_size_bytes: nullable
    # height: nullable
    # species_id: nullable
    # status: has default value
    # total_ratings: nullable, has default value
    # updated_at: has default value
    # width: nullable

    # Optional fields
    approved_at: datetime.datetime | None = Field(default=None)
    approved_by: UUID | None = Field(default=None)
    approved_for_training: bool | None = Field(default=None)
    average_human_rating: Decimal | None = Field(default=None)
    clip_model_version: str | None = Field(default=None)
    clip_score: Decimal | None = Field(default=None)
    clip_scored_at: datetime.datetime | None = Field(default=None)
    composite_score: Decimal | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    deleted_at: datetime.datetime | None = Field(default=None)
    description: str | None = Field(default=None)
    file_format: str | None = Field(default=None)
    file_path: str | None = Field(default=None)
    file_size_bytes: int | None = Field(default=None)
    height: int | None = Field(default=None)
    image_type: str | None = Field(default=None)
    species_id: int | None = Field(default=None)
    status: PublicImageStatusEnum | None = Field(default=None)
    total_ratings: int | None = Field(default=None)
    updated_at: datetime.datetime | None = Field(default=None)
    user_id: UUID | None = Field(default=None)
    width: int | None = Field(default=None)
