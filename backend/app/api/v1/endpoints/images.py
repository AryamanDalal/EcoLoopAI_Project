"""Image gallery and generation endpoints.

``GET /images/species`` serves the public gallery. ``POST /images/generate``
returns 202 immediately and runs the (slow) Replicate call in a background task
that reports progress over SSE; ``GET /images/generation/{id}/status`` is the
polling fallback for clients whose SSE connection dropped. Generation state is
held in the in-memory ``generation_tracker``, so it does not survive a restart.
"""

from logging import getLogger
from typing import List
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import UUID4

from app.api.dependencies import get_current_user_id, get_images_service
from app.api.v1.schemas.images_schemas import (
    GenerateImageAcceptedResponse,
    GenerateImageRequest,
    GenerationStatusResponse,
    ImageForDisplayResponse,
    ImagesListForModelOverviewResponse,
)
from app.core.background import spawn
from app.core.request_context import get_request_id
from app.models.enum_types import PublicImageStatusEnum
from app.services.generated_images_service import generated_images_service
from app.services.generation_tracker import generation_tracker
from app.services.image_generation_provider import ModelInferenceError
from app.services.images_service import ImagesService
from app.services.sse_broker import sse_broker

logger = getLogger(__name__)
router = APIRouter(prefix="/images", tags=["images"])


@router.get("/species", response_model=ImagesListForModelOverviewResponse)
async def get_images_by_species(
    species_name: str,
    amount: int = 4,
    statuses: list[PublicImageStatusEnum] | None = Query(default=None, alias="status"),
    images_service: ImagesService = Depends(get_images_service),
):
    """Return images for a whale species by common name.

    Args:
        species_name: Common name (e.g. "Humpback Whale").
        amount: Maximum number of images to return (default 4).
        status: Optional repeatable query parameter
            (``?status=approved&status=clip_passed``) filtering by
            ``PublicImageStatusEnum``. Defaults to approved images only.
    """
    try:
        images_model = await images_service.get_images_for_species_name(
            species_name,
            amount,
            statuses=statuses or None,
        )
    except Exception as exc:
        logger.error(
            "Error fetching images for species=%s statuses=%s request_id=%s: %s",
            species_name,
            [item.value for item in statuses] if statuses else ["approved"],
            get_request_id(),
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load images",
        ) from exc

    images: List[ImageForDisplayResponse] = []
    if images_model:
        for img in images_model:
            images.append(
                ImageForDisplayResponse(
                    id=img.id,
                    url=img.file_path,
                    description=img.description,
                    created_at=img.created_at,
                )
            )

    return ImagesListForModelOverviewResponse(images=images, total=len(images))


async def _generate_background(
    generation_id: UUID4,
    prompt: str,
    user_id: UUID4,
    request: GenerateImageRequest,
) -> None:
    """Generate the image, record the outcome in the tracker and push SSE events."""
    try:
        result = await generated_images_service.generate_and_save_image(
            prompt_text=prompt,
            user_id=user_id,
            species_name=request.species_name,
            selected_tags=request.selected_tags,
            is_freeform=request.is_freeform,
            lora_model_id=request.lora_model_id,
        )

        if not result:
            generation_tracker.set_status(
                generation_id, "failed", error="Image generation failed"
            )
            await sse_broker.publish(
                user_id,
                {
                    "type": "image_generation_failed",
                    "generation_id": str(generation_id),
                    "error": "Image generation failed",
                },
            )
            return

        generated_image, public_url, clip_score, clip_status = result
        logger.info(
            "Background generation completed generation_id=%s image_id=%s "
            "clip_score=%s clip_status=%s request_id=%s",
            generation_id,
            generated_image.image_id,
            clip_score,
            clip_status,
            get_request_id(),
        )

        generation_tracker.set_status(
            generation_id,
            "completed",
            image_url=public_url,
            image_id=str(generated_image.image_id),
            prompt_id=str(generated_image.prompt_id),
            clip_score=clip_score,
            clip_status=clip_status,
        )
        await sse_broker.publish(
            user_id,
            {
                "type": "image_generation_completed",
                "generation_id": str(generation_id),
                "image_url": public_url,
                "image_id": str(generated_image.image_id),
                "prompt_id": str(generated_image.prompt_id),
                "clip_score": clip_score,
                "clip_status": clip_status,
            },
        )

    except ModelInferenceError as exc:
        # Provider errors carry a user-readable message; surface it as-is.
        logger.error(
            "Background generation model error generation_id=%s request_id=%s: %s",
            generation_id,
            get_request_id(),
            exc,
        )
        generation_tracker.set_status(generation_id, "failed", error=str(exc))
        await sse_broker.publish(
            user_id,
            {
                "type": "image_generation_failed",
                "generation_id": str(generation_id),
                "error": str(exc),
            },
        )
    except Exception as exc:
        logger.error(
            "Background generation unexpected error generation_id=%s request_id=%s: %s",
            generation_id,
            get_request_id(),
            exc,
            exc_info=True,
        )
        generation_tracker.set_status(
            generation_id, "failed", error="An unexpected error occurred"
        )
        await sse_broker.publish(
            user_id,
            {
                "type": "image_generation_failed",
                "generation_id": str(generation_id),
                "error": "An unexpected error occurred",
            },
        )


@router.post(
    "/generate",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=GenerateImageAcceptedResponse,
)
async def generate_image(
    request: GenerateImageRequest,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Queue an image generation and return its tracking id immediately."""
    prompt = request.prompt if request.prompt else "A majestic whale"
    generation_id = uuid4()

    logger.info(
        "Starting generation user_id=%s generation_id=%s request_id=%s "
        "prompt_length=%s species=%s lora_model_id=%s",
        user_id,
        generation_id,
        get_request_id(),
        len(prompt),
        request.species_name,
        request.lora_model_id,
    )

    # The owner is recorded so the polling endpoint can refuse other users.
    generation_tracker.set_status(generation_id, "started", user_id=str(user_id))
    generation_tracker.start_cleanup_loop()

    await sse_broker.publish(
        user_id,
        {
            "type": "image_generation_started",
            "generation_id": str(generation_id),
        },
    )

    spawn(
        _generate_background(generation_id, prompt, user_id, request),
        name=f"generate-image-{generation_id}",
    )

    return GenerateImageAcceptedResponse(
        generation_id=generation_id,
        status="started",
    )


@router.get(
    "/generation/{generation_id}/status", response_model=GenerationStatusResponse
)
async def get_generation_status(
    generation_id: UUID4,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Polling fallback for clients whose SSE connection dropped."""
    entry = generation_tracker.get_status(generation_id)
    # Another user's generation is reported as missing rather than forbidden so
    # the endpoint does not confirm which ids exist.
    if entry is None or entry.get("user_id") != str(user_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generation not found or expired",
        )
    return GenerationStatusResponse(generation_id=generation_id, **entry)
