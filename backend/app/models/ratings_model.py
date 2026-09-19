"""Pydantic schemas for the `ratings` table (one row per user per image)."""

from __future__ import annotations
from typing import TYPE_CHECKING
from pydantic import Field, UUID4
import datetime

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import Images


class RatingsBaseSchema(CustomModel):

    # pk
    id: UUID4

    # Columns
    comment: str | None = Field(default=None)
    created_at: datetime.datetime
    image_id: UUID4
    rating_value: int
    updated_at: datetime.datetime
    user_id: UUID4


class Ratings(RatingsBaseSchema):
    """## Ratings Schema for Pydantic

    Operational class
    Inherits from RatingsBaseSchema. Add any customization here.
    """

    # Foreign Keys
    image: Images | None = Field(default=None)


class RatingsInsert(CustomModelInsert):

    # Primary Keys
    id: UUID4 | None = Field(default=None)

    # Field properties:
    # comment: nullable
    # created_at: has default value
    # updated_at: has default value

    # Required fields
    image_id: UUID4
    rating_value: int
    user_id: UUID4

    # Optional fields
    comment: str | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    updated_at: datetime.datetime | None = Field(default=None)


class RatingsUpdate(CustomModelUpdate):

    # Primary Keys
    id: UUID4 | None = Field(default=None)

    # Field properties:
    # comment: nullable
    # created_at: has default value
    # updated_at: has default value

    # Optional fields
    comment: str | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    image_id: UUID4 | None = Field(default=None)
    rating_value: int | None = Field(default=None)
    updated_at: datetime.datetime | None = Field(default=None)
    user_id: UUID4 | None = Field(default=None)
