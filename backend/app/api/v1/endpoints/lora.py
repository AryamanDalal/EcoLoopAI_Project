"""LoRA model and training endpoints.

Covers listing and importing LoRA weights (Replicate-trained or HuggingFace),
uploading training images with an optional caption manifest, and starting,
polling and cancelling Replicate training jobs. Training status reaches the
client two ways: Replicate webhooks (``webhooks.py``) and a background poller
spawned here, so local development works without a public webhook URL.
Client-facing error details are fixed strings; the underlying exception is
logged with a traceback instead of being echoed to the browser.
"""

import csv
import io
from collections import Counter
from logging import getLogger
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import UUID4

from app.api.dependencies import get_current_user_id
from app.core.background import spawn
from app.services.lora_service import lora_service
from app.services.training_service import (
    training_service,
    build_training_update_event,
    TERMINAL_JOB_STATUSES,
)
from app.services.supabase_storage_service import supabase_storage
from app.services.sse_broker import sse_broker
from app.api.v1.schemas.lora_schemas import (
    LoraModelResponse,
    LoraModelsListResponse,
    HFValidateRequest,
    HFValidationResponse,
    HFImportRequest,
    TrainingJobResponse,
    TrainingJobsListResponse,
    TrainingUploadItemResponse,
    UploadTrainingImagesResponse,
    StartTrainingRequest,
    StartTrainingResponse,
    TrainingImageResponse,
    TrainingImagesListResponse,
)

logger = getLogger(__name__)
router = APIRouter(prefix="/lora", tags=["lora"])


def _serialize_lora_model(model, *, is_owner: bool) -> LoraModelResponse:
    return LoraModelResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        trigger_word=model.trigger_word,
        source_type=model.source_type,
        model_type=model.model_type,
        weights_url=model.weights_url,
        external_url=model.external_url,
        thumbnail_url=model.thumbnail_url,
        version=model.version,
        parent_model_id=model.parent_model_id,
        is_owner=is_owner,
        created_at=model.created_at,
    )


def _serialize_training_job(job) -> TrainingJobResponse:
    return TrainingJobResponse(
        id=job.id,
        model_name=job.model_name,
        trigger_word=job.trigger_word,
        model_type=job.model_type,
        status=job.status,
        progress=float(job.progress) if job.progress is not None else None,
        error_message=job.error_message,
        estimated_cost=float(job.estimated_cost) if job.estimated_cost else None,
        actual_cost=float(job.actual_cost) if job.actual_cost else None,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        output_model_id=job.output_lora_model_id,
        parent_lora_model_id=job.parent_lora_model_id,
    )


async def _parse_caption_manifest(captions_file: UploadFile) -> dict[str, str]:
    """Parse a captions CSV keyed by filename or image_key."""
    raw = await captions_file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Caption CSV must be valid UTF-8 text",
        ) from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Caption CSV must include a header row",
        )

    field_lookup = {
        field.strip().lower(): field
        for field in reader.fieldnames
        if field and field.strip()
    }
    key_field = field_lookup.get("filename") or field_lookup.get("image_key")
    caption_field = field_lookup.get("caption")
    if not key_field or not caption_field:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Caption CSV must include filename or image_key, and caption columns",
        )

    captions: dict[str, str] = {}
    for line_number, row in enumerate(reader, start=2):
        values = list(row.values()) if row else []
        if not values or not any((value or "").strip() for value in values):
            continue

        key = (row.get(key_field) or "").strip()
        caption = (row.get(caption_field) or "").strip()
        if not key or not caption:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Caption CSV row {line_number} must include a key and caption",
            )
        if key in captions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Caption CSV contains duplicate key '{key}'",
            )
        captions[key] = caption

    if not captions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Caption CSV did not contain any usable caption rows",
        )

    return captions


# ============================================================================
# LoRA Models Endpoints
# ============================================================================


@router.get("/models", response_model=LoraModelsListResponse)
async def list_models(user_id: UUID4 = Depends(get_current_user_id)):
    """List LoRA models visible to the current user (public plus their own)."""
    try:
        models = await lora_service.list_available_models(user_id)

        return LoraModelsListResponse(
            models=[_serialize_lora_model(m, is_owner=m.is_owner) for m in models],
            total=len(models),
        )

    except Exception as e:
        logger.error("Error listing LoRA models: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list models",
        )


@router.get("/models/{model_id}", response_model=LoraModelResponse)
async def get_model(model_id: UUID4, user_id: UUID4 = Depends(get_current_user_id)):
    """Get details of a specific LoRA model."""
    try:
        model = await lora_service.get_model(model_id, user_id)

        if not model:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Model not found or access denied",
            )

        return _serialize_lora_model(
            model,
            is_owner=model.user_id == user_id if model.user_id else False,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error getting model %s: %s", model_id, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get model",
        )


# ============================================================================
# HuggingFace Import Endpoints
# ============================================================================


@router.post("/models/validate-hf", response_model=HFValidationResponse)
async def validate_huggingface(
    request: HFValidateRequest,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Check that a HuggingFace repo holds LoRA weights and detect Flux vs SDXL."""
    try:
        result = await lora_service.validate_huggingface(request.hf_repo_id)

        return HFValidationResponse(
            is_valid=result.is_valid,
            model_type=result.model_type,
            suggested_name=result.suggested_name,
            suggested_trigger_word=result.suggested_trigger_word,
            weights_file=result.weights_file,
            error_message=result.error_message,
            repo_info=result.repo_info,
        )

    except Exception as e:
        logger.error("Error validating HuggingFace repo: %s", e, exc_info=True)
        return HFValidationResponse(
            is_valid=False,
            error_message="Validation failed due to an unexpected error",
        )


@router.post("/models/import-hf", response_model=LoraModelResponse)
async def import_huggingface(
    request: HFImportRequest,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Register a HuggingFace LoRA for the current user, optionally caching weights."""
    try:
        model = await lora_service.import_huggingface_model(
            user_id=user_id,
            hf_repo_id=request.hf_repo_id,
            name=request.model_name,
            trigger_word=request.trigger_word,
            model_type=request.model_type,
            cache_weights=request.cache_weights,
        )

        if not model:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to import model. Please check the repository URL.",
            )

        return _serialize_lora_model(model, is_owner=True)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error importing HuggingFace model: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to import model",
        )


@router.get(
    "/models/{model_id}/training-images", response_model=TrainingImagesListResponse
)
async def get_training_images_for_model(
    model_id: UUID4,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Return the training image/caption pairs used to create a trained LoRA model."""
    try:
        model = await lora_service.get_model(model_id, user_id)

        if not model:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Model not found or access denied",
            )

        if not model.training_job_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This model does not have persisted training images",
            )

        items = await training_service.list_training_images(model.training_job_id)

        return TrainingImagesListResponse(
            items=[TrainingImageResponse(**item) for item in items],
            total=len(items),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Error getting training images for model %s: %s",
            model_id,
            e,
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load training images",
        )


# ============================================================================
# Training Endpoints
# ============================================================================


@router.post("/training/upload-images", response_model=UploadTrainingImagesResponse)
async def upload_training_images(
    files: List[UploadFile] = File(...),
    captions_file: UploadFile | None = File(default=None),
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Stage training images (and optional caption CSV) and return their URLs.

    Non-image parts are ignored. When a caption manifest is supplied every
    image filename must appear in it, and filenames must be unique so the
    mapping is unambiguous.
    """
    try:
        image_files = [
            file
            for file in files
            if file.content_type and file.content_type.startswith("image/")
        ]

        if len(image_files) < 1 or len(image_files) > 20:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please upload between 1 and 20 images",
            )

        manifest_captions: dict[str, str] | None = None
        if captions_file is not None:
            manifest_captions = await _parse_caption_manifest(captions_file)
            filename_counts = Counter(
                (file.filename or "").strip() for file in image_files
            )
            duplicate_names = sorted(
                name for name, count in filename_counts.items() if name and count > 1
            )
            if duplicate_names:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Duplicate image filenames are not supported when using a caption file: "
                        + ", ".join(duplicate_names)
                    ),
                )

            image_names = {(file.filename or "").strip() for file in image_files}
            missing = sorted(image_names - set(manifest_captions))
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Caption CSV is missing captions for: " + ", ".join(missing),
                )

        uploaded_items: list[TrainingUploadItemResponse] = []
        # No training job exists yet at upload time, so files are staged under a
        # per-user prefix derived from the user id; start_training later records
        # the final URLs against the real job.
        job_id = str(user_id)[:8]

        for index, file in enumerate(image_files):
            image_data = await file.read()
            original_filename = file.filename or f"image_{index:03d}.jpg"

            url = await supabase_storage.upload_training_image(
                image_data=image_data,
                user_id=str(user_id),
                job_id=job_id,
                original_filename=original_filename,
            )

            if not url:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to upload training image '{original_filename}'",
                )

            uploaded_items.append(
                TrainingUploadItemResponse(
                    index=index,
                    original_filename=original_filename,
                    url=url,
                    caption=(
                        manifest_captions.get(original_filename)
                        if manifest_captions
                        else None
                    ),
                )
            )

        uploaded_urls = [item.url for item in uploaded_items]

        return UploadTrainingImagesResponse(
            items=uploaded_items,
            urls=uploaded_urls,
            count=len(uploaded_items),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error uploading training images: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload images",
        )


@router.post("/training/start", response_model=StartTrainingResponse)
async def start_training(
    request: StartTrainingRequest,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Create a Replicate training job from previously uploaded image URLs."""
    try:
        training_pairs_payload: list[dict] | None = None
        image_urls_payload: list[str] | None = None

        if request.training_pairs:
            for pair in request.training_pairs:
                if not pair.caption.strip():
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Every training pair must include a non-empty caption",
                    )
            training_pairs_payload = [
                {
                    "image_url": pair.image_url,
                    "caption": pair.caption.strip(),
                    "original_filename": pair.original_filename,
                }
                for pair in request.training_pairs
            ]
        elif request.image_urls:
            image_urls_payload = request.image_urls
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide training_pairs or image_urls",
            )

        job = await training_service.create_training_job(
            user_id=user_id,
            model_name=request.model_name,
            trigger_word=request.trigger_word,
            model_type=request.model_type,
            image_urls=image_urls_payload,
            training_pairs=training_pairs_payload,
            parent_lora_model_id=request.parent_lora_model_id,
        )

        if not job:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create training job",
            )

        await sse_broker.publish(
            user_id=user_id,
            event=build_training_update_event(job),
        )

        # Background poller so status updates arrive even when Replicate
        # webhooks cannot reach this server (e.g. localhost).
        if job.replicate_training_id:
            spawn(
                training_service.poll_training_status(
                    replicate_training_id=job.replicate_training_id,
                    user_id=user_id,
                ),
                name=f"poll-training-{job.replicate_training_id}",
            )

        return StartTrainingResponse(job=_serialize_training_job(job))

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error starting training: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to start training",
        )


@router.get("/training/{job_id}", response_model=TrainingJobResponse)
async def get_training_status(
    job_id: UUID4,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Get the status of a training job."""
    try:
        job = await training_service.get_job(job_id, user_id)

        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Training job not found",
            )

        return _serialize_training_job(job)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error getting training job %s: %s", job_id, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get training job",
        )


@router.get("/training", response_model=TrainingJobsListResponse)
async def list_training_jobs(user_id: UUID4 = Depends(get_current_user_id)):
    """List all training jobs for the current user.

    Automatically syncs any non-terminal jobs with Replicate before
    returning, so the user always sees the latest status.
    """
    try:
        jobs = await training_service.list_user_jobs(user_id)

        # Sync non-terminal jobs with Replicate on each page visit
        for job in jobs:
            if job.status not in TERMINAL_JOB_STATUSES and job.replicate_training_id:
                updated = await training_service.sync_training_from_replicate(
                    job.replicate_training_id,
                )
                if updated:
                    await sse_broker.publish(
                        user_id=user_id,
                        event=build_training_update_event(updated),
                    )

        # Re-fetch after sync so response reflects any updates
        jobs = await training_service.list_user_jobs(user_id)

        return TrainingJobsListResponse(
            jobs=[_serialize_training_job(job) for job in jobs],
            total=len(jobs),
        )

    except Exception as e:
        logger.error("Error listing training jobs: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list training jobs",
        )


@router.post("/training/{job_id}/cancel")
async def cancel_training(
    job_id: UUID4,
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Cancel a pending or running training job."""
    try:
        job = await training_service.cancel_job(job_id, user_id)

        if not job:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not cancel training job",
            )

        await sse_broker.publish(
            user_id=user_id,
            event=build_training_update_event(job),
        )

        return {"message": "Training job cancelled"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error cancelling training job %s: %s", job_id, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel training job",
        )
