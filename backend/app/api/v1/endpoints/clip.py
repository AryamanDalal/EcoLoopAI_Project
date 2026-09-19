"""Manual CLIP re-evaluation of a stored image.

Uploads and generations are scored automatically; this route exists so an
authenticated operator can re-run the whale/no-whale check on a specific image
(for example after the centroid is regenerated). Because the service downloads
``image_url`` server-side, the URL must point at the project's own Supabase
storage host; anything else is rejected to prevent the endpoint being used as
an SSRF proxy.
"""

from logging import getLogger
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import UUID4

from app.api.dependencies import get_clip_service, get_current_user_id
from app.api.v1.schemas.clip_schemas import (
    ClipEvaluateRequest,
    ClipEvaluateResponse,
)
from app.core.settings import settings
from app.services.clip_service import ImageDownloadError

if TYPE_CHECKING:
    from app.services.clip_service import ClipService

logger = getLogger(__name__)
router = APIRouter(prefix="/clip", tags=["clip"])


def _ensure_storage_host(image_url: str) -> None:
    """Reject URLs whose host is not the configured Supabase project."""
    allowed_host = urlparse(settings.supabase_url).netloc
    if not allowed_host or urlparse(image_url).netloc != allowed_host:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="image_url must point at the project's storage host",
        )


@router.post("/evaluate", response_model=ClipEvaluateResponse)
async def evaluate_image(
    request: ClipEvaluateRequest,
    user_id: UUID4 = Depends(get_current_user_id),
    clip_service: "ClipService" = Depends(get_clip_service),
):
    """Download the image, score it against the whale centroid, and persist the result.

    Returns the score, whether it clears the configured threshold, and the new
    image status (``clip_passed`` or ``clip_failed``).
    """
    _ensure_storage_host(request.image_url)

    try:
        logger.info(
            "Evaluating image %s requested by user %s", request.image_id, user_id
        )

        clip_score, new_status = await clip_service.evaluate_and_update_image(
            image_id=request.image_id,
            image_url=request.image_url,
        )

        passes_threshold = clip_score >= clip_service.threshold

        logger.info(
            "Image %s evaluated: score=%.4f status=%s",
            request.image_id,
            clip_score,
            new_status,
        )

        return ClipEvaluateResponse(
            success=True,
            image_id=request.image_id,
            clip_score=clip_score,
            passes_threshold=passes_threshold,
            threshold=clip_service.threshold,
            status=new_status.value,
            message=f"Image {'passed' if passes_threshold else 'failed'} CLIP evaluation",
        )

    except ImageDownloadError as exc:
        logger.warning("Could not download image %s: %s", request.image_id, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not download image from the provided URL",
        ) from exc
    except ValueError as exc:
        # The service raises ValueError when the image row does not exist.
        logger.warning("CLIP evaluation rejected: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found",
        ) from exc
    except Exception as exc:
        logger.error(
            "Error evaluating image %s: %s", request.image_id, exc, exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to evaluate image",
        ) from exc
