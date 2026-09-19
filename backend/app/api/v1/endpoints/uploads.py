"""Community image upload endpoint.

Accepts a multipart form with the image plus a consent statement and optional
species metadata, then hands the bytes to ``UploadService`` for storage and
CLIP moderation. Content type and size are checked here, before the body is
read into memory, so oversized or non-image uploads are rejected cheaply. CLIP
is optional at this layer: if the model cannot be loaded the upload is still
stored and left in ``pending_clip`` for the startup reconciliation pass.
"""

from logging import getLogger
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import StringConstraints

from app.api.dependencies import get_clip_service, get_current_user_id
from app.api.v1.schemas.uploads_schemas import UploadResponse
from app.core.settings import settings
from app.services.upload_service import UploadService, upload_service

router = APIRouter(prefix="/uploads", tags=["uploads"])
logger = getLogger(__name__)

_Consent = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2)]


def _get_upload_service() -> UploadService:
    return upload_service


def _get_optional_clip_service():
    """Return the CLIP service, or None when the model is unavailable."""
    try:
        return get_clip_service()
    except Exception as exc:
        logger.warning("CLIP service unavailable for upload moderation: %s", exc)
        return None


@router.post("", response_model=UploadResponse)
async def upload_image(
    consent: _Consent = Form(...),
    notes: Optional[str] = Form(None),
    species_id: Optional[int] = Form(None),
    species_name: Optional[str] = Form(None),
    file: UploadFile = File(...),
    user_id: UUID = Depends(get_current_user_id),
    service: UploadService = Depends(_get_upload_service),
    clip_service=Depends(_get_optional_clip_service),
) -> UploadResponse:
    content_type = file.content_type or ""
    if not content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only image uploads are accepted",
        )

    max_bytes = settings.max_upload_bytes
    # Read one byte past the limit so an oversized file is detected without
    # buffering the whole thing.
    file_bytes = await file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Image exceeds the {max_bytes // (1024 * 1024)} MB upload limit",
        )

    payload = await service.handle_upload(
        user_id=user_id,
        filename=file.filename or "upload.jpg",
        file_bytes=file_bytes,
        content_type=content_type,
        consent=consent,
        notes=notes,
        species_id=species_id,
        species_name=species_name,
        clip_service=clip_service,
    )
    return UploadResponse(**payload)
