"""Request/response schemas for the /ratings endpoints."""

from pydantic import BaseModel, Field, UUID4


class RatingRequest(BaseModel):
    image_id: UUID4 = Field(..., description="UUID of the image being rated")
    rating_value: int = Field(
        ...,
        ge=1,
        le=5,
        description="Whole-number user rating between 1 and 5",
    )


class RatingResponse(BaseModel):
    image_id: UUID4
    rating_value: int
    average_human_rating: float
    total_ratings: int


class UserRatingsRequest(BaseModel):
    image_ids: list[UUID4] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="List of image UUIDs to look up ratings for",
    )


class UserRatingsResponse(BaseModel):
    ratings: dict[str, int] = Field(
        ...,
        description="Mapping of image_id → rating_value for images the user has rated",
    )
