"""Request/response schemas for the /clip endpoints."""

from pydantic import BaseModel, Field, UUID4
from typing import Optional


class ClipEvaluateRequest(BaseModel):
    """Request model for CLIP image evaluation."""

    image_id: UUID4 = Field(..., description="UUID of the image to evaluate")
    image_url: str = Field(..., description="URL of the image to evaluate")


class ClipEvaluateResponse(BaseModel):
    """Response model for CLIP image evaluation."""

    success: bool = Field(..., description="Whether the evaluation was successful")
    image_id: UUID4 = Field(..., description="UUID of the evaluated image")
    clip_score: float = Field(..., description="CLIP similarity score (0-1)")
    passes_threshold: bool = Field(
        ..., description="Whether the score passes the threshold"
    )
    threshold: float = Field(..., description="The threshold value used")
    status: str = Field(
        ..., description="New image status (clip_passed or clip_failed)"
    )
    message: Optional[str] = Field(None, description="Additional information")
