"""Pydantic schemas for the `generated_images` child table.

Holds the generation parameters (prompt, batch, seed, LoRA) for an image whose
base row lives in `images`; `image_id` is that row's id.
"""

from __future__ import annotations

from decimal import Decimal
from pydantic import Field, UUID4, Json
from typing import TYPE_CHECKING, Any
import datetime

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import Images, Prompts

# The column is `model_checkpoint_id`, but pydantic v2 reserves the `model_`
# prefix as a protected namespace and warns on such field names, so the
# attribute is `field_model_checkpoint_id` with an alias carrying the real
# column name for (de)serialisation. populate_by_name is off, so construct
# these models with the alias (`model_checkpoint_id=...`), not the field name.


class GeneratedImagesBaseSchema(CustomModel):

    # pk
    image_id: UUID4

    # Columns
    created_at: datetime.datetime
    field_model_checkpoint_id: int | None = Field(
        default=None, alias="model_checkpoint_id"
    )
    generation_batch_id: UUID4
    generation_parameters: dict | list[dict] | list[Any] | Json | None = Field(
        default=None
    )
    guidance_scale: Decimal | None = Field(default=None)
    inference_steps: int | None = Field(default=None)
    model_id: str | None = Field(default=None)
    prompt_id: UUID4
    seed: int | None = Field(default=None)
    lora_model_id: UUID4 | None = Field(default=None)


class GeneratedImages(GeneratedImagesBaseSchema):
    """Row as read, with optional joined parent image and prompt."""

    # Foreign Keys
    image: Images | None = Field(default=None)
    prompt: Prompts | None = Field(default=None)


class GeneratedImagesInsert(CustomModelInsert):
    """GeneratedImages Insert Schema"""

    # pk
    image_id: UUID4

    # Field properties:
    # created_at: has default value
    # field_model_checkpoint_id: nullable
    # generation_parameters: nullable
    # guidance_scale: nullable
    # inference_steps: nullable
    # seed: nullable

    # Required fields
    generation_batch_id: UUID4
    prompt_id: UUID4

    # Optional fields
    created_at: datetime.datetime | None = Field(default=None)
    field_model_checkpoint_id: int | None = Field(
        default=None, alias="model_checkpoint_id"
    )
    generation_parameters: dict | list[dict] | list[Any] | Json | None = Field(
        default=None
    )
    guidance_scale: Decimal | None = Field(default=None)
    inference_steps: int | None = Field(default=None)
    model_id: str | None = Field(default=None)
    seed: int | None = Field(default=None)
    lora_model_id: UUID4 | None = Field(default=None)


class GeneratedImagesUpdate(CustomModelUpdate):
    """GeneratedImages Update Schema"""

    # pk
    image_id: UUID4 | None = Field(default=None)

    # Field properties:
    # created_at: has default value
    # field_model_checkpoint_id: nullable
    # generation_parameters: nullable
    # guidance_scale: nullable
    # inference_steps: nullable
    # seed: nullable

    # Optional fields
    created_at: datetime.datetime | None = Field(default=None)
    field_model_checkpoint_id: int | None = Field(
        default=None, alias="model_checkpoint_id"
    )
    generation_batch_id: UUID4 | None = Field(default=None)
    generation_parameters: dict | list[dict] | list[Any] | Json | None = Field(
        default=None
    )
    guidance_scale: Decimal | None = Field(default=None)
    inference_steps: int | None = Field(default=None)
    model_id: str | None = Field(default=None)
    prompt_id: UUID4 | None = Field(default=None)
    seed: int | None = Field(default=None)
    lora_model_id: UUID4 | None = Field(default=None)
