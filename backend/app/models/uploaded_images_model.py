"""Pydantic schemas for the `uploaded_images` child table (capture metadata)."""

from __future__ import annotations
from decimal import Decimal
from pydantic import Field, UUID4, Json
from typing import TYPE_CHECKING, Any
import datetime

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import Images


class UploadedImagesBaseSchema(CustomModel):

    # Primary Keys
    image_id: UUID4

    # Columns
    capture_location_lat: Decimal | None = Field(default=None)
    capture_location_lon: Decimal | None = Field(default=None)
    capture_timestamp: datetime.datetime | None = Field(default=None)
    created_at: datetime.datetime
    equipment_used: str | None = Field(default=None)
    extra_metadata: dict | list[dict] | list[Any] | Json | None = Field(default=None)
    original_filename: str | None = Field(default=None)
    upload_batch_id: UUID4 | None = Field(default=None)


class UploadedImages(UploadedImagesBaseSchema):
    """## UploadedImages Schema for Pydantic

    Operational class
    Inherits from UploadedImagesBaseSchema. Add any customization here.
    """

    # Foreign Keys
    image: Images | None = Field(default=None)


class UploadedImagesInsert(CustomModelInsert):

    # Primary Keys
    image_id: UUID4

    # Field properties:
    # capture_location_lat: nullable
    # capture_location_lon: nullable
    # capture_timestamp: nullable
    # created_at: has default value
    # equipment_used: nullable
    # extra_metadata: nullable
    # original_filename: nullable
    # upload_batch_id: nullable

    # Optional fields
    capture_location_lat: Decimal | None = Field(default=None)
    capture_location_lon: Decimal | None = Field(default=None)
    capture_timestamp: datetime.datetime | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    equipment_used: str | None = Field(default=None)
    extra_metadata: dict | list[dict] | list[Any] | Json | None = Field(default=None)
    original_filename: str | None = Field(default=None)
    upload_batch_id: UUID4 | None = Field(default=None)


class UploadedImagesUpdate(CustomModelUpdate):

    # Primary Keys
    image_id: UUID4 | None = Field(default=None)

    # Field properties:
    # capture_location_lat: nullable
    # capture_location_lon: nullable
    # capture_timestamp: nullable
    # created_at: has default value
    # equipment_used: nullable
    # extra_metadata: nullable
    # original_filename: nullable
    # upload_batch_id: nullable

    # Optional fields
    capture_location_lat: Decimal | None = Field(default=None)
    capture_location_lon: Decimal | None = Field(default=None)
    capture_timestamp: datetime.datetime | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    equipment_used: str | None = Field(default=None)
    extra_metadata: dict | list[dict] | list[Any] | Json | None = Field(default=None)
    original_filename: str | None = Field(default=None)
    upload_batch_id: UUID4 | None = Field(default=None)
