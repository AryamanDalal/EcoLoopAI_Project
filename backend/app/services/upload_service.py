"""User image uploads: storage, ``images``/``uploaded_images`` rows, CLIP check.

The CLIP evaluator is injected per call so the endpoint can skip moderation
(``clip_service=None``) and so tests never load the real model.
"""

from logging import getLogger
from typing import Optional, Protocol
from uuid import UUID, uuid4

from fastapi import HTTPException, status

from app.db.supabase.sb_images_repo import SupabaseImagesRepository
from app.db.supabase.sb_uploaded_images_repo import SupabaseUploadedImagesRepository
from app.db.supabase.sb_whale_species_repo import SupabaseWhaleSpeciesRepository
from app.models.enum_types import PublicImageStatusEnum
from app.models.images_model import ImagesInsert, ImagesUpdate
from app.models.uploaded_images_model import UploadedImagesInsert
from app.core.request_context import get_request_id
from app.services.supabase_storage_service import (
    SupabaseStorageService,
    supabase_storage,
)

logger = getLogger(__name__)


class ClipEvaluator(Protocol):
    """The slice of ClipService that uploads need; lets tests inject a stub."""

    async def evaluate_and_update_image(
        self,
        image_id: UUID,
        image_url: str,
    ) -> tuple[float, PublicImageStatusEnum]: ...


class UploadService:
    """Stores a user upload, records its metadata and runs CLIP moderation."""

    def __init__(
        self,
        images_repo: Optional[SupabaseImagesRepository] = None,
        uploaded_repo: Optional[SupabaseUploadedImagesRepository] = None,
        species_repo: Optional[SupabaseWhaleSpeciesRepository] = None,
        storage_service: Optional[SupabaseStorageService] = None,
    ):
        self.images_repo = images_repo or SupabaseImagesRepository()
        self.uploaded_repo = uploaded_repo or SupabaseUploadedImagesRepository()
        self.species_repo = species_repo or SupabaseWhaleSpeciesRepository()
        self.storage_service = storage_service or supabase_storage

    @staticmethod
    def _build_response(
        *,
        image_id: UUID,
        public_url: str,
        status: PublicImageStatusEnum,
        clip_score: Optional[float],
        message: str,
    ) -> dict:
        return {
            "image_id": image_id,
            "public_url": public_url,
            "status": status,
            "clip_score": clip_score,
            "message": message,
        }

    async def _resolve_species_id(
        self, species_id: Optional[int], species_name: Optional[str]
    ) -> Optional[int]:
        if species_id is not None:
            return species_id
        if not species_name:
            return None
        species = await self.species_repo.get_by_name(species_name)
        return species.id if species else None

    async def handle_upload(
        self,
        *,
        user_id: UUID,
        filename: str,
        file_bytes: bytes,
        content_type: str,
        consent: str,
        notes: Optional[str],
        species_id: Optional[int],
        species_name: Optional[str],
        clip_service: Optional[ClipEvaluator] = None,
    ) -> dict:
        resolved_species_id = await self._resolve_species_id(species_id, species_name)
        if species_name and resolved_species_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown species '{species_name}'",
            )

        public_url = await self.storage_service.upload_user_image(file_bytes, filename)
        if not public_url:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to store file",
            )

        # Always start as PENDING_CLIP; only CLIP evaluation sets the real status
        initial_status = PublicImageStatusEnum.PENDING_CLIP
        image_payload = ImagesInsert(
            id=uuid4(),
            file_path=public_url,
            image_type="uploaded",
            user_id=user_id,
            species_id=resolved_species_id,
            status=initial_status,
            file_format=content_type,
        )
        image_record = await self.images_repo.insert(image_payload)
        if not image_record:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to persist uploaded image metadata",
            )

        metadata_payload = UploadedImagesInsert(
            image_id=image_record.id,
            original_filename=filename,
            extra_metadata=(
                {"consent": consent, "notes": notes} if notes else {"consent": consent}
            ),
        )
        await self.uploaded_repo.insert(metadata_payload)
        logger.info(
            "Stored user upload image_id=%s species_id=%s request_id=%s",
            image_record.id,
            resolved_species_id,
            get_request_id(),
        )

        if clip_service is None:
            return self._build_response(
                image_id=image_record.id,
                public_url=public_url,
                status=PublicImageStatusEnum.PENDING_CLIP,
                clip_score=None,
                message="Upload stored successfully (CLIP moderation pending).",
            )

        try:
            clip_score, clip_status = await clip_service.evaluate_and_update_image(
                image_id=image_record.id,
                image_url=public_url,
            )
        except Exception as exc:
            logger.warning(
                "CLIP moderation failed for upload image_id=%s request_id=%s: %s",
                image_record.id,
                get_request_id(),
                exc,
            )
            # Mark as CLIP_FAILED; never fake a passing score
            await self.images_repo.update(
                image_record.id,
                ImagesUpdate(status=PublicImageStatusEnum.CLIP_FAILED),
            )
            return self._build_response(
                image_id=image_record.id,
                public_url=public_url,
                status=PublicImageStatusEnum.CLIP_FAILED,
                clip_score=None,
                message="Upload stored successfully (CLIP moderation failed).",
            )

        if clip_status == PublicImageStatusEnum.CLIP_PASSED:
            message = "Upload stored successfully and passed CLIP moderation."
        else:
            message = "Upload stored successfully but was flagged by CLIP moderation."

        return self._build_response(
            image_id=image_record.id,
            public_url=public_url,
            status=clip_status,
            clip_score=clip_score,
            message=message,
        )


upload_service = UploadService()
