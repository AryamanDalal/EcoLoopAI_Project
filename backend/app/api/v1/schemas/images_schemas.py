"""Request/response schemas for the /images endpoints."""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImageForDisplayResponse(BaseModel):
    id: UUID
    url: str
    description: str | None = None
    created_at: datetime


class ImagesListForModelOverviewResponse(BaseModel):
    images: List[ImageForDisplayResponse]
    total: int


class GenerateImageRequest(BaseModel):
    prompt: Optional[str] = Field(
        None,
        min_length=1,
        max_length=1000,
        description="Text prompt for image generation",
    )
    species_name: Optional[str] = Field(
        None, max_length=100, description="Whale species name"
    )
    selected_tags: Optional[List[int]] = Field(
        None, max_length=20, description="List of tag IDs"
    )
    is_freeform: bool = Field(True, description="Whether the prompt is freeform text")
    lora_model_id: Optional[UUID] = Field(
        None, description="Optional LoRA model ID for custom model generation"
    )


class GenerateImageAcceptedResponse(BaseModel):
    generation_id: UUID = Field(
        ..., description="ID to track generation progress via SSE"
    )
    status: str = Field(default="started", description="Initial status")


class GenerationStatusResponse(BaseModel):
    """Polling view of a generation; mirrors the ``image_generation_completed`` SSE event.

    The tracker entry also carries the owner's ``user_id``, which is checked by
    the endpoint and deliberately not echoed here.
    """

    model_config = ConfigDict(extra="ignore")

    generation_id: UUID
    status: str = Field(..., description="started | completed | failed")
    image_url: Optional[str] = None
    image_id: Optional[UUID] = None
    prompt_id: Optional[UUID] = None
    clip_score: Optional[float] = None
    clip_status: Optional[str] = None
    error: Optional[str] = None
