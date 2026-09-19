"""Pydantic schemas for the `lora_models` table.

A LoRA can come from a Replicate training job, a HuggingFace adapter repo, or
be the seeded system default; `source_type`/`model_type` hold the enum values
as plain strings because that is how PostgREST returns them.
"""

from __future__ import annotations
from pydantic import Field, UUID4
from typing import TYPE_CHECKING, Optional, List
import datetime
from enum import Enum

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import TrainingJobs


class LoraSourceType(str, Enum):
    """Source type for LoRA models"""

    REPLICATE_TRAINED = "replicate_trained"
    HUGGINGFACE = "huggingface"
    SYSTEM_DEFAULT = "system_default"


class LoraModelType(str, Enum):
    """Base model type for LoRA"""

    FLUX = "flux"
    SDXL = "sdxl"


class LoraModelsBaseSchema(CustomModel):
    """Base schema for LoRA models"""

    # Primary key
    id: UUID4

    # Core fields
    name: str
    description: Optional[str] = None
    trigger_word: Optional[str] = None

    # Classification
    source_type: str  # LoraSourceType value
    model_type: str  # LoraModelType value

    # Storage/reference URLs
    weights_url: Optional[str] = None
    external_url: Optional[str] = None
    replicate_model_version: Optional[str] = None

    # Ownership and visibility
    user_id: Optional[UUID4] = None
    is_public: bool = True
    is_active: bool = True

    # Metadata
    thumbnail_url: Optional[str] = None
    training_job_id: Optional[UUID4] = None
    version: int = 1
    parent_model_id: Optional[UUID4] = None
    sample_images: Optional[List[str]] = None
    metadata: Optional[dict] = None

    # Timestamps
    created_at: datetime.datetime
    updated_at: datetime.datetime


class LoraModels(LoraModelsBaseSchema):
    """LoRA Models operational class"""

    # Foreign Keys (optional, for joins)
    training_job: Optional[TrainingJobs] = Field(default=None)


class LoraModelsInsert(CustomModelInsert):
    """Schema for inserting new LoRA models"""

    # Primary key (auto-generated if not provided)
    id: Optional[UUID4] = Field(default=None)

    # Required fields
    name: str
    source_type: str  # LoraSourceType value
    model_type: str  # LoraModelType value

    # Optional fields
    description: Optional[str] = None
    trigger_word: Optional[str] = None
    weights_url: Optional[str] = None
    external_url: Optional[str] = None
    replicate_model_version: Optional[str] = None
    user_id: Optional[UUID4] = None
    is_public: bool = True
    is_active: bool = True
    thumbnail_url: Optional[str] = None
    training_job_id: Optional[UUID4] = None
    version: int = 1
    parent_model_id: Optional[UUID4] = None
    sample_images: Optional[List[str]] = None
    metadata: Optional[dict] = None
    created_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None


class LoraModelsUpdate(CustomModelUpdate):
    """Schema for updating LoRA models"""

    # All fields optional for partial updates
    name: Optional[str] = None
    description: Optional[str] = None
    trigger_word: Optional[str] = None
    source_type: Optional[str] = None
    model_type: Optional[str] = None
    weights_url: Optional[str] = None
    external_url: Optional[str] = None
    replicate_model_version: Optional[str] = None
    user_id: Optional[UUID4] = None
    is_public: Optional[bool] = None
    is_active: Optional[bool] = None
    thumbnail_url: Optional[str] = None
    training_job_id: Optional[UUID4] = None
    version: Optional[int] = None
    parent_model_id: Optional[UUID4] = None
    sample_images: Optional[List[str]] = None
    metadata: Optional[dict] = None
    updated_at: Optional[datetime.datetime] = None
