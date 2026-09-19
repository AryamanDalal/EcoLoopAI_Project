"""Request/response schemas for the /lora endpoints."""

from pydantic import BaseModel, Field
from typing import Any, Dict, List, Literal, Optional
from datetime import datetime
from uuid import UUID


# ============================================================================
# LoRA Models Schemas
# ============================================================================


class LoraModelResponse(BaseModel):
    """Response schema for a LoRA model"""

    id: UUID
    name: str
    description: Optional[str] = None
    trigger_word: Optional[str] = None
    source_type: str  # 'replicate_trained', 'huggingface', 'system_default'
    model_type: str  # 'flux' or 'sdxl'
    weights_url: Optional[str] = None
    external_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    version: int = 1
    parent_model_id: Optional[UUID] = None
    is_owner: bool = False
    created_at: datetime


class LoraModelsListResponse(BaseModel):
    """Response schema for list of LoRA models"""

    models: List[LoraModelResponse]
    total: int


# ============================================================================
# HuggingFace Validation Schemas
# ============================================================================


class HFValidateRequest(BaseModel):
    """Request to validate a HuggingFace LoRA repository"""

    hf_repo_id: str = Field(
        ...,
        min_length=3,
        max_length=200,
        description="HuggingFace repository ID (e.g., 'fofr/flux-80s-cyberpunk')",
        examples=["fofr/flux-80s-cyberpunk", "ostris/ikea-instructions-lora-sdxl"],
    )


class HFValidationResponse(BaseModel):
    """Response from HuggingFace validation"""

    is_valid: bool
    model_type: Optional[str] = None  # 'flux' or 'sdxl'
    suggested_name: Optional[str] = None
    suggested_trigger_word: Optional[str] = None
    weights_file: Optional[str] = None
    error_message: Optional[str] = None
    repo_info: Optional[Dict[str, Any]] = None


class HFImportRequest(BaseModel):
    """Request to import a LoRA model from HuggingFace"""

    hf_repo_id: str = Field(
        ...,
        min_length=3,
        max_length=200,
        description="HuggingFace repository ID",
    )
    model_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Display name for the model",
    )
    trigger_word: Optional[str] = Field(
        None,
        max_length=100,
        description="Trigger word for the model (optional)",
    )
    model_type: Literal["flux", "sdxl"] = Field(
        ...,
        description="Base model family the LoRA targets",
    )
    cache_weights: bool = Field(
        False,
        description=(
            "Copy the weights into project storage. Off by default because the "
            "download runs synchronously inside the request."
        ),
    )


# ============================================================================
# Training Job Schemas
# ============================================================================


class TrainingJobResponse(BaseModel):
    """Response schema for a training job"""

    id: UUID
    model_name: str
    trigger_word: str
    model_type: str  # 'flux' or 'sdxl'
    status: str  # 'pending', 'uploading', 'queued', 'processing', 'succeeded', 'failed', 'cancelled'
    progress: Optional[float] = None
    error_message: Optional[str] = None
    estimated_cost: Optional[float] = None
    actual_cost: Optional[float] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    output_model_id: Optional[UUID] = None
    parent_lora_model_id: Optional[UUID] = None


class TrainingJobsListResponse(BaseModel):
    """Response schema for list of training jobs"""

    jobs: List[TrainingJobResponse]
    total: int


class TrainingUploadItemResponse(BaseModel):
    """Uploaded training image with optional caption mapping"""

    index: int
    original_filename: str
    url: str
    caption: Optional[str] = None


class UploadTrainingImagesResponse(BaseModel):
    """Response after uploading training images"""

    items: List[TrainingUploadItemResponse]
    urls: List[str]
    count: int


class TrainingPairRequest(BaseModel):
    """Image/caption pair used for training"""

    image_url: str = Field(
        ...,
        min_length=1,
        description="URL of the uploaded training image",
    )
    caption: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Caption paired with the training image",
    )
    original_filename: Optional[str] = Field(
        default=None,
        max_length=255,
        description=(
            "The user's original filename for the image, as returned by the "
            "training upload endpoint. Stored alongside the image so the "
            "training record shows a meaningful name instead of the storage UUID."
        ),
    )


class StartTrainingRequest(BaseModel):
    """Request to start a new training job"""

    model_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Name for the trained model",
    )
    trigger_word: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Trigger word for the LoRA (should be unique, e.g., 'MYTRGR42')",
    )
    model_type: Literal["flux", "sdxl"] = Field(
        ...,
        description="Base model family to train against",
    )
    image_urls: Optional[List[str]] = Field(
        None,
        min_length=10,
        max_length=20,
        description="Legacy URLs of training images (10-20 images required)",
    )
    training_pairs: Optional[List[TrainingPairRequest]] = Field(
        None,
        min_length=10,
        max_length=20,
        description="Image/caption pairs for training (10-20 pairs required)",
    )
    parent_lora_model_id: Optional[UUID] = Field(
        None,
        description="Existing trained model to retrain using the combined dataset",
    )


class StartTrainingResponse(BaseModel):
    """Response after starting training"""

    job: TrainingJobResponse
    message: str = "Training job created successfully"


class TrainingImageResponse(BaseModel):
    """Single persisted training image used by a model."""

    image_url: str
    caption: Optional[str] = None
    original_filename: Optional[str] = None


class TrainingImagesListResponse(BaseModel):
    """Response schema for list of training images."""

    items: List[TrainingImageResponse]
    total: int
