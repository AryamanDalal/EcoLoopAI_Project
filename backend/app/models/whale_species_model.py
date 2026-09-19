"""Pydantic schemas for the `whale_species` table (integer primary key)."""

from __future__ import annotations
from pydantic import Field
from typing import Any, TYPE_CHECKING
from pydantic import Json
import datetime

from app.models.custom_models import CustomModel, CustomModelInsert, CustomModelUpdate

if TYPE_CHECKING:
    from app.models import Images, Prompts


class WhaleSpeciesBaseSchema(CustomModel):

    # Primary Keys
    id: int

    # Columns
    characteristics: dict | list[dict] | list[Any] | Json | None = Field(default=None)
    common_name: str
    created_at: datetime.datetime
    description: str | None = Field(default=None)
    family: str | None = Field(default=None)
    genus: str | None = Field(default=None)
    scientific_name: str
    updated_at: datetime.datetime


class WhaleSpecies(WhaleSpeciesBaseSchema):
    """## WhaleSpecies Schema for Pydantic

    Operational class
    Inherits from WhaleSpeciesBaseSchema. Add any customization here.
    """

    # Foreign Keys
    images: list[Images] | None = Field(default=None)
    prompts: list[Prompts] | None = Field(default=None)


class WhaleSpeciesInsert(CustomModelInsert):

    # Primary Keys
    id: int | None = Field(default=None)  # has default value, auto-generated

    # Field properties:
    # characteristics: nullable
    # created_at: has default value
    # description: nullable
    # family: nullable
    # genus: nullable
    # updated_at: has default value

    # Required fields
    common_name: str
    scientific_name: str

    # Optional fields
    characteristics: dict | list[dict] | list[Any] | Json | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    description: str | None = Field(default=None)
    family: str | None = Field(default=None)
    genus: str | None = Field(default=None)
    updated_at: datetime.datetime | None = Field(default=None)


class WhaleSpeciesUpdate(CustomModelUpdate):

    # Primary Keys
    id: int | None = Field(default=None)

    # Field properties:
    # characteristics: nullable
    # created_at: has default value
    # description: nullable
    # family: nullable
    # genus: nullable
    # updated_at: has default value

    # Optional fields
    characteristics: dict | list[dict] | list[Any] | Json | None = Field(default=None)
    common_name: str | None = Field(default=None)
    created_at: datetime.datetime | None = Field(default=None)
    description: str | None = Field(default=None)
    family: str | None = Field(default=None)
    genus: str | None = Field(default=None)
    scientific_name: str | None = Field(default=None)
    updated_at: datetime.datetime | None = Field(default=None)
