"""Community rating endpoints.

Ratings are upserted per (user, image); the service recomputes the image's
running average so the response can echo it back without a second query.
"""

from logging import getLogger

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import UUID4

from app.api.dependencies import get_current_user_id, get_ratings_service
from app.api.v1.schemas.ratings_schemas import (
    RatingRequest,
    RatingResponse,
    UserRatingsRequest,
    UserRatingsResponse,
)
from app.services.ratings_service import RatingImageNotFoundError, RatingsService

logger = getLogger(__name__)
router = APIRouter(prefix="/ratings", tags=["ratings"])


@router.post("", response_model=RatingResponse)
async def create_or_update_rating(
    request: RatingRequest,
    user_id: UUID4 = Depends(get_current_user_id),
    ratings_service: RatingsService = Depends(get_ratings_service),
) -> RatingResponse:
    """Create or replace the current user's rating for an image."""
    try:
        result = await ratings_service.create_or_update_rating(
            image_id=request.image_id,
            user_id=user_id,
            rating_value=request.rating_value,
        )
        return RatingResponse(
            image_id=result.image_id,
            rating_value=result.rating_value,
            average_human_rating=result.average_human_rating,
            total_ratings=result.total_ratings,
        )
    except RatingImageNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.error("Failed to save rating: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save rating",
        ) from exc


@router.post("/mine", response_model=UserRatingsResponse)
async def get_user_ratings(
    request: UserRatingsRequest,
    user_id: UUID4 = Depends(get_current_user_id),
    ratings_service: RatingsService = Depends(get_ratings_service),
) -> UserRatingsResponse:
    """Return the current user's ratings for the given image IDs.

    A POST rather than GET so a gallery page can look up many IDs at once
    without hitting URL length limits.
    """
    try:
        ratings = await ratings_service.get_user_ratings(user_id, request.image_ids)
        return UserRatingsResponse(ratings=ratings)
    except Exception as exc:
        logger.error("Failed to fetch user ratings: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch ratings",
        ) from exc
