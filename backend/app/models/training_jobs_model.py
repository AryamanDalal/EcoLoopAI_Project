"""Pydantic schemas for the `training_jobs` table (Replicate LoRA training runs)."""

from __future__ import annotations
from pydantic import Field, UUID4
from typing import TYPE_CHECKING, Optional
import datetime
from enum import Enum
from decimal import Decimal

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import LoraModels


class TrainingJobStatus(str, Enum):
    """Status of a training job"""

    PENDING = "pending"
    UPLOADING = "uploading"
    QUEUED = "queued"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TrainingJobsBaseSchema(CustomModel):
    """Base schema for training jobs"""

    # Primary key
    id: UUID4

    # User reference
    user_id: UUID4

    # Job configuration
    model_name: str
    trigger_word: str
    model_type: str  # 'flux' or 'sdxl'
    trainer_model: str

    # Replicate integration
    replicate_training_id: Optional[str] = None

    # Status tracking
    status: str = "pending"  # TrainingJobStatus value
    progress: Optional[Decimal] = None
    error_message: Optional[str] = None

    # Input/output
    input_images_url: Optional[str] = None
    output_weights_url: Optional[str] = None
    output_lora_model_id: Optional[UUID4] = None
    parent_lora_model_id: Optional[UUID4] = None

    # Cost tracking
    estimated_cost: Optional[Decimal] = None
    actual_cost: Optional[Decimal] = None

    # Timestamps
    created_at: datetime.datetime
    started_at: Optional[datetime.datetime] = None
    completed_at: Optional[datetime.datetime] = None
    updated_at: datetime.datetime


class TrainingJobs(TrainingJobsBaseSchema):
    """Training Jobs operational class"""

    # Foreign Keys (optional, for joins)
    output_lora_model: Optional[LoraModels] = Field(default=None)


class TrainingJobsInsert(CustomModelInsert):
    """Schema for inserting new training jobs"""

    # Primary key (auto-generated if not provided)
    id: Optional[UUID4] = Field(default=None)

    # Required fields
    user_id: UUID4
    model_name: str
    trigger_word: str
    model_type: str  # 'flux' or 'sdxl'
    trainer_model: str

    # Optional fields
    replicate_training_id: Optional[str] = None
    status: str = "pending"
    progress: Optional[Decimal] = None
    error_message: Optional[str] = None
    input_images_url: Optional[str] = None
    output_weights_url: Optional[str] = None
    output_lora_model_id: Optional[UUID4] = None
    parent_lora_model_id: Optional[UUID4] = None
    estimated_cost: Optional[Decimal] = None
    actual_cost: Optional[Decimal] = None
    created_at: Optional[datetime.datetime] = None
    started_at: Optional[datetime.datetime] = None
    completed_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None


class TrainingJobsUpdate(CustomModelUpdate):
    """Schema for updating training jobs"""

    # All fields optional for partial updates
    model_name: Optional[str] = None
    trigger_word: Optional[str] = None
    model_type: Optional[str] = None
    trainer_model: Optional[str] = None
    replicate_training_id: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[Decimal] = None
    error_message: Optional[str] = None
    input_images_url: Optional[str] = None
    output_weights_url: Optional[str] = None
    output_lora_model_id: Optional[UUID4] = None
    parent_lora_model_id: Optional[UUID4] = None
    estimated_cost: Optional[Decimal] = None
    actual_cost: Optional[Decimal] = None
    started_at: Optional[datetime.datetime] = None
    completed_at: Optional[datetime.datetime] = None
    updated_at: Optional[datetime.datetime] = None
