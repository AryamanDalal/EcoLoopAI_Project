"""LoRA training jobs: ZIP assembly, Replicate trainer launch, status tracking.

Training job status is kept in sync with Replicate through three
overlapping mechanisms, because any single one of them can miss an update:
  1. Incoming Replicate webhook (see app/api/v1/endpoints/webhooks.py) --
     the primary, near-real-time path.
  2. A background poller spawned per-job from app/api/v1/endpoints/lora.py
     (see poll_training_status below) -- a fallback for when webhooks are
     delayed, dropped, or unreachable (e.g. no public webhook URL configured
     for local dev).
  3. On-demand / startup reconciliation (see reconcile_pending_jobs, called
     from app.main on server startup and available for manual refresh) --
     a last-resort sweep that catches anything the other two missed, such
     as jobs that were still in-flight when the server was last restarted.
All three ultimately funnel through handle_webhook() so the update logic
only needs to be implemented once.

All ``requests``/Replicate SDK calls are blocking and are run through
``asyncio.to_thread`` so the event loop keeps serving requests while a training
ZIP is assembled or Replicate is polled.
"""

from __future__ import annotations
from typing import Optional, List
from uuid import UUID, uuid4
from logging import getLogger
from datetime import datetime, timezone
from decimal import Decimal
import asyncio
import io
import csv
import re
import zipfile
import replicate

import requests as http_requests

from app.models import (
    TrainingJobs,
    TrainingJobsInsert,
    TrainingJobsUpdate,
    TrainingJobStatus,
    ImagesInsert,
    ImagesUpdate,
    TrainingImagesInsert,
)
from app.models.enum_types import PublicImageStatusEnum
from app.db.supabase import SupabaseTrainingJobsRepository
from app.db.supabase.sb_images_repo import SupabaseImagesRepository
from app.db.supabase.sb_training_images_repo import SupabaseTrainingImagesRepository
from app.services.supabase_storage_service import supabase_storage
from app.services.lora_service import lora_service
from app.core.settings import settings

logger = getLogger(__name__)
TERMINAL_JOB_STATUSES = {
    TrainingJobStatus.SUCCEEDED.value,
    TrainingJobStatus.FAILED.value,
    TrainingJobStatus.CANCELLED.value,
}
PERCENT_PROGRESS_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)%")
STEP_PROGRESS_RE = re.compile(r"step[^0-9]*(\d+)\s*/\s*(\d+)", re.IGNORECASE)


def build_training_update_event(job: TrainingJobs) -> dict:
    """Build the canonical SSE payload for training job updates."""
    return {
        "type": "training_update",
        "job_id": str(job.id),
        "status": job.status,
        "model_name": job.model_name,
        "progress": float(job.progress) if job.progress is not None else None,
        "error_message": job.error_message,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "output_model_id": (
            str(job.output_lora_model_id) if job.output_lora_model_id else None
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


class TrainingService:
    """Creates, starts, tracks and cancels LoRA training jobs on Replicate."""

    def __init__(
        self,
        repository: Optional[SupabaseTrainingJobsRepository] = None,
        images_repo: Optional[SupabaseImagesRepository] = None,
        training_images_repo: Optional[SupabaseTrainingImagesRepository] = None,
    ):
        self.repository = repository or SupabaseTrainingJobsRepository()
        self._images_repo = images_repo or SupabaseImagesRepository()
        self._training_images_repo = (
            training_images_repo or SupabaseTrainingImagesRepository()
        )
        self._client: Optional[replicate.Client] = None
        if settings.replicate_api_token:
            self._client = replicate.Client(api_token=settings.replicate_api_token)

    async def create_training_job(
        self,
        user_id: UUID,
        model_name: str,
        trigger_word: str,
        model_type: str,
        image_urls: Optional[List[str]] = None,
        training_pairs: Optional[List[dict]] = None,
        parent_lora_model_id: Optional[UUID] = None,
    ) -> Optional[TrainingJobs]:
        """
        Create and start a new LoRA training job.

        Args:
            user_id: User creating the training job
            model_name: Name for the trained model
            trigger_word: Trigger word for the LoRA
            model_type: 'flux' or 'sdxl'
            image_urls: Legacy list of URLs to training images
            training_pairs: Image/caption pairs to use for training
            parent_lora_model_id: Existing trained model being retrained

        Returns:
            Created TrainingJobs record or None if failed
        """
        if not self._client:
            logger.error("Replicate client not initialized")
            return None

        job_id: Optional[UUID] = None
        try:
            has_manual_captions = bool(training_pairs)

            # Determine trainer model and cost estimate
            if model_type == "flux":
                trainer_model = settings.flux_trainer_model
                estimated_cost = Decimal(str(settings.flux_training_cost_estimate))
            else:
                trainer_model = settings.sdxl_trainer_model
                estimated_cost = Decimal(str(settings.sdxl_training_cost_estimate))

            # Create training job record first so training_images FK is satisfied
            job_id = uuid4()
            job_insert = TrainingJobsInsert(
                id=job_id,
                user_id=user_id,
                model_name=model_name,
                trigger_word=trigger_word,
                model_type=model_type,
                trainer_model=trainer_model,
                status=TrainingJobStatus.PENDING.value,
                estimated_cost=estimated_cost,
                parent_lora_model_id=parent_lora_model_id,
            )

            job = await self.repository.insert(job_insert)
            if not job:
                logger.error("Failed to create training job record")
                return None

            # Create ZIP file from image URLs (also persists training images to DB)
            zip_url = await self._create_training_zip(
                user_id,
                job_id,
                model_type,
                image_urls=image_urls or [],
                training_pairs=training_pairs or [],
            )
            if not zip_url:
                logger.error("Failed to create training images ZIP for job %s", job_id)
                await self._mark_job_failed(
                    job_id, "Failed to build the training image archive"
                )
                return None

            # Update the job with the ZIP URL
            job = (
                await self.repository.update(
                    job_id,
                    TrainingJobsUpdate(input_images_url=zip_url),
                )
                or job
            )
            job.input_images_url = zip_url

            # Start training on Replicate
            return await self._start_replicate_training(
                job,
                has_manual_captions=has_manual_captions,
            )

        except Exception as e:
            logger.error("Error creating training job: %s", e, exc_info=True)
            if job_id is not None:
                await self._mark_job_failed(job_id, f"Failed to start training: {e}")
            return None

    async def _mark_job_failed(self, job_id: UUID, error_message: str) -> None:
        """Record a FAILED status so the job does not sit in PENDING forever.

        Jobs without a ``replicate_training_id`` are invisible to the poller and
        the reconciliation sweep, so this is the only thing that closes them.
        Guarded so a database failure does not mask the original error.
        """
        try:
            await self.repository.update(
                job_id,
                TrainingJobsUpdate(
                    status=TrainingJobStatus.FAILED.value,
                    completed_at=datetime.now(timezone.utc),
                    error_message=error_message,
                ),
            )
        except Exception as exc:
            logger.error("Could not mark training job %s as failed: %s", job_id, exc)

    async def _create_training_zip(
        self,
        user_id: UUID,
        job_id: UUID,
        model_type: str,
        image_urls: List[str],
        training_pairs: List[dict],
    ) -> Optional[str]:
        """Download images and create a ZIP file for training"""
        try:
            zip_buffer = io.BytesIO()
            pair_inputs = training_pairs or [
                {"image_url": url, "caption": None} for url in image_urls
            ]

            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                caption_rows: list[tuple[str, str]] = []
                for i, pair in enumerate(pair_inputs):
                    url = pair["image_url"]
                    caption = (pair.get("caption") or "").strip()

                    response = await asyncio.to_thread(
                        http_requests.get, url, timeout=30
                    )
                    response.raise_for_status()

                    ext = self._infer_extension(
                        response.headers.get("content-type", ""),
                        url,
                    )
                    stem = f"image_{i:03d}"
                    filename = f"{stem}{ext}"
                    zf.writestr(filename, response.content)
                    logger.info("Added %s to training ZIP", filename)

                    # Prefer the user's filename when the caller supplied it;
                    # the URL's last segment is only a fallback (see
                    # _extract_original_filename).
                    original_filename = (
                        pair.get("original_filename")
                        or self._extract_original_filename(url)
                        or filename
                    )
                    await self._persist_training_image(
                        user_id=user_id,
                        job_id=job_id,
                        file_path=url,
                        file_format=ext.lstrip("."),
                        caption=caption or None,
                        original_filename=original_filename,
                    )

                    if caption:
                        if model_type == "flux":
                            zf.writestr(f"{stem}.txt", caption)
                        else:
                            caption_rows.append((caption, filename))

                if model_type == "sdxl" and caption_rows:
                    caption_buffer = io.StringIO()
                    writer = csv.writer(caption_buffer)
                    writer.writerow(["caption", "image_file"])
                    writer.writerows(caption_rows)
                    zf.writestr("caption.csv", caption_buffer.getvalue())

            zip_buffer.seek(0)
            zip_data = zip_buffer.getvalue()

            # Upload to Supabase storage
            zip_url = await supabase_storage.upload_training_images_zip(
                zip_data=zip_data,
                user_id=str(user_id),
                job_id=str(job_id),
            )

            return zip_url

        except Exception as e:
            logger.error("Error creating training ZIP: %s", e, exc_info=True)
            return None

    async def list_training_images(
        self, training_job_id: UUID
    ) -> List[dict[str, str | None]]:
        """Return persisted training images and captions for a training job."""
        images = await self._training_images_repo.get_by_training_job(training_job_id)
        items: List[dict[str, str | None]] = []

        for training_image in images:
            image = await self._images_repo.get_by_id(training_image.image_id)
            if image is None:
                logger.warning(
                    "Training image %s is missing its base image record",
                    training_image.image_id,
                )
                continue

            items.append(
                {
                    "image_url": image.file_path,
                    "caption": training_image.caption,
                    "original_filename": training_image.original_filename,
                }
            )

        return items

    @staticmethod
    def _infer_extension(content_type: str, url: str) -> str:
        if "png" in content_type or url.lower().endswith(".png"):
            return ".png"
        if "webp" in content_type or url.lower().endswith(".webp"):
            return ".webp"
        if (
            "jpeg" in content_type
            or "jpg" in content_type
            or url.lower().endswith(".jpeg")
        ):
            return ".jpeg"
        return ".jpg"

    async def _persist_training_image(
        self,
        user_id: UUID,
        job_id: UUID,
        file_path: str,
        file_format: str,
        caption: str | None,
        original_filename: str,
    ) -> None:
        """Insert a training image into the images and training_images tables,
        then run CLIP evaluation to populate the score fields."""
        try:
            image_record = await self._images_repo.insert(
                ImagesInsert(
                    id=uuid4(),
                    file_path=file_path,
                    image_type="training",
                    user_id=user_id,
                    description=caption,
                    file_format=file_format,
                    status=PublicImageStatusEnum.PENDING_CLIP,
                )
            )
            if not image_record:
                logger.warning(
                    "Failed to persist training image to images table: %s",
                    original_filename,
                )
                return

            await self._training_images_repo.insert(
                TrainingImagesInsert(
                    image_id=image_record.id,
                    training_job_id=job_id,
                    original_filename=original_filename,
                    caption=caption,
                )
            )
            logger.info(
                "Persisted training image %s (image_id=%s)",
                original_filename,
                image_record.id,
            )

            # Run CLIP evaluation (non-fatal; mark as CLIP_FAILED on error)
            try:
                from app.services.clip_service import get_clip_service_instance

                clip_svc = get_clip_service_instance()
                score, clip_status = await clip_svc.evaluate_and_update_image(
                    image_id=image_record.id,
                    image_url=file_path,
                )
                logger.info(
                    "CLIP scored training image %s: score=%.4f status=%s",
                    original_filename,
                    score,
                    clip_status,
                )
            except Exception as clip_exc:
                logger.warning(
                    "CLIP evaluation failed for training image %s: %s",
                    original_filename,
                    clip_exc,
                )
                await self._images_repo.update(
                    image_record.id,
                    ImagesUpdate(status=PublicImageStatusEnum.CLIP_FAILED),
                )
        except Exception as e:
            logger.warning(
                "Non-fatal: failed to persist training image %s: %s",
                original_filename,
                e,
            )

    @staticmethod
    def _extract_original_filename(url: str) -> str | None:
        """Last path segment of an image URL, as a last-resort display name.

        Storage object names are random UUIDs (SupabaseStorageService), so this
        carries no trace of the user's filename; callers should pass
        ``original_filename`` in the training pair whenever they have it.
        """
        try:
            from urllib.parse import urlparse, unquote

            path = urlparse(url).path
            last_segment = unquote(path.split("/")[-1])
            return last_segment if last_segment else None
        except Exception:
            return None

    @staticmethod
    def _updated_job_or_fallback(
        job: TrainingJobs,
        updated_job: Optional[TrainingJobs],
        **fallback_updates,
    ) -> TrainingJobs:
        if updated_job is not None:
            return updated_job
        for key, value in fallback_updates.items():
            setattr(job, key, value)
        return job

    def _create_destination_model(self, model_name: str) -> bool:
        """Blocking: create the Replicate destination model if it does not exist.

        Uses the REST endpoint rather than ``self._client.models.create`` so an
        "already exists" response can be recognised from the status code alone
        instead of parsing SDK exception payloads. Visibility comes from
        ``settings.replicate_model_visibility`` (default private) because the
        model may be trained on unpublished research imagery.
        """
        try:
            sanitized_name = model_name.lower().replace(" ", "-").replace("_", "-")
            response = http_requests.post(
                "https://api.replicate.com/v1/models",
                headers={
                    "Authorization": f"Bearer {settings.replicate_api_token}",
                    "Content-Type": "application/json",
                },
                json={
                    "owner": settings.replicate_username,
                    "name": sanitized_name,
                    "visibility": settings.replicate_model_visibility,
                    "hardware": "gpu-l40s",
                },
                timeout=30,
            )
            # 201 = created; 409 and 422 are how Replicate reports that the
            # name is already taken on this account.
            if response.status_code in [201, 409, 422]:
                logger.info(
                    "Destination model created/exists: %s/%s",
                    settings.replicate_username,
                    sanitized_name,
                )
                return True
            logger.error(
                "Failed to create destination model: %s - %s",
                response.status_code,
                response.text,
            )
            return False
        except Exception as e:
            logger.error("Error creating destination model: %s", e)
            return False

    async def _start_replicate_training(
        self,
        job: TrainingJobs,
        *,
        has_manual_captions: bool,
    ) -> Optional[TrainingJobs]:
        """Start training on Replicate"""
        if not self._client:
            return job

        try:
            # Construct webhook URL (optional; polling handles updates when unset)
            webhook_url = None
            if settings.replicate_webhook_base_url:
                base = settings.replicate_webhook_base_url.rstrip("/")
                webhook_url = f"{base}/api/v1/webhooks/replicate/training"

            # Construct destination model name
            sanitized_name = job.model_name.lower().replace(" ", "-").replace("_", "-")
            destination = f"{settings.replicate_username}/{sanitized_name}"

            # Create destination model on Replicate first
            if not await asyncio.to_thread(
                self._create_destination_model, job.model_name
            ):
                updated_job = await self.repository.update(
                    job.id,
                    TrainingJobsUpdate(
                        status=TrainingJobStatus.FAILED.value,
                        error_message="Failed to create destination model on Replicate",
                    ),
                )
                return self._updated_job_or_fallback(
                    job,
                    updated_job,
                    status=TrainingJobStatus.FAILED.value,
                    error_message="Failed to create destination model on Replicate",
                )

            logger.info(
                "Starting Replicate training for job %s trainer=%s destination=%s "
                "webhook=%s",
                job.id,
                job.trainer_model,
                destination,
                webhook_url or "(none, using polling)",
            )

            if job.model_type == "flux":
                training_input = {
                    "input_images": job.input_images_url,
                    "trigger_word": job.trigger_word,
                    "steps": 1000,
                    "lora_rank": 16,
                    "autocaption": not has_manual_captions,
                }
            else:
                # SDXL trainer input (stability-ai/sdxl)
                training_input = {
                    "input_images": job.input_images_url,
                    "token_string": job.trigger_word,
                    "caption_prefix": f"a photo of {job.trigger_word}",
                    "is_lora": True,
                    "max_train_steps": 1000,
                    "resolution": 1024,
                }

            # Build create kwargs; omit webhook when no URL is configured
            create_kwargs: dict = {
                "version": job.trainer_model,
                "input": training_input,
                "destination": destination,
            }
            if webhook_url:
                create_kwargs["webhook"] = webhook_url
                create_kwargs["webhook_events_filter"] = [
                    "start",
                    "logs",
                    "output",
                    "completed",
                ]

            training = await asyncio.to_thread(
                self._client.trainings.create, **create_kwargs
            )

            # Update job with Replicate training ID
            updated_job = await self.repository.update(
                job.id,
                TrainingJobsUpdate(
                    replicate_training_id=training.id,
                    status=TrainingJobStatus.QUEUED.value,
                ),
            )

            logger.info("Training started with Replicate ID: %s", training.id)
            return self._updated_job_or_fallback(
                job,
                updated_job,
                replicate_training_id=training.id,
                status=TrainingJobStatus.QUEUED.value,
            )

        except replicate.exceptions.ReplicateError as exc:
            error_msg = f"Replicate error: {exc.detail or exc.title or str(exc)}"
            logger.error("Replicate training error for job %s: %s", job.id, error_msg)
            updated_job = await self.repository.update(
                job.id,
                TrainingJobsUpdate(
                    status=TrainingJobStatus.FAILED.value,
                    error_message=error_msg,
                ),
            )
            return self._updated_job_or_fallback(
                job,
                updated_job,
                status=TrainingJobStatus.FAILED.value,
                error_message=error_msg,
            )
        except Exception as e:
            error_msg = f"Training error: {str(e)}"
            logger.error(
                "Error starting Replicate training for job %s: %s",
                job.id,
                e,
                exc_info=True,
            )
            updated_job = await self.repository.update(
                job.id,
                TrainingJobsUpdate(
                    status=TrainingJobStatus.FAILED.value,
                    error_message=error_msg,
                ),
            )
            return self._updated_job_or_fallback(
                job,
                updated_job,
                status=TrainingJobStatus.FAILED.value,
                error_message=error_msg,
            )

    @staticmethod
    def _extract_progress(logs: Optional[str]) -> Optional[Decimal]:
        if not logs:
            return None

        percent_matches = PERCENT_PROGRESS_RE.findall(logs)
        if percent_matches:
            value = Decimal(percent_matches[-1])
            if Decimal("0") <= value <= Decimal("100"):
                return value

        step_matches = STEP_PROGRESS_RE.findall(logs)
        if step_matches:
            current, total = step_matches[-1]
            total_steps = Decimal(total)
            if total_steps > 0:
                return (Decimal(current) / total_steps) * Decimal("100")

        return None

    async def handle_webhook(self, payload: dict) -> Optional[TrainingJobs]:
        """
        Handle Replicate training webhook.

        Called when training status changes (start, completed).

        Returns:
            The updated TrainingJobs record, or None if the job could not
            be found or an error occurred.  The caller (webhooks endpoint)
            uses the returned job to publish SSE events.
        """
        try:
            training_id = payload.get("id")
            status = (payload.get("status") or "").lower()
            output = payload.get("output") or {}
            if not isinstance(output, dict):
                output = {}
            logs = payload.get("logs")

            logger.info(
                "Received training webhook: %s, status: %s", training_id, status
            )

            # Find the training job
            job = await self.repository.get_by_replicate_id(training_id)
            if not job:
                logger.warning(
                    "No training job found for Replicate ID: %s", training_id
                )
                return None

            if job.status in TERMINAL_JOB_STATUSES:
                logger.info(
                    "Ignoring webhook for terminal training job %s current_status=%s incoming_status=%s",
                    job.id,
                    job.status,
                    status,
                )
                return None

            if status in {"starting", "processing"}:
                progress = self._extract_progress(logs)
                update = TrainingJobsUpdate(
                    status=TrainingJobStatus.PROCESSING.value,
                    started_at=job.started_at or datetime.now(timezone.utc),
                    progress=progress,
                )
                if (
                    job.status == TrainingJobStatus.PROCESSING.value
                    and job.started_at is not None
                    and (progress is None or progress == job.progress)
                ):
                    return None

                updated_job = await self.repository.update(
                    job.id,
                    update,
                )
                return self._updated_job_or_fallback(
                    job,
                    updated_job,
                    status=TrainingJobStatus.PROCESSING.value,
                    started_at=job.started_at or datetime.now(timezone.utc),
                    progress=progress,
                )

            elif status == "succeeded":
                # Extract output weights URL and version
                weights_url = output.get("weights")
                version = output.get("version")

                lora_model = await lora_service.create_from_training(
                    user_id=job.user_id,
                    name=job.model_name,
                    trigger_word=job.trigger_word,
                    model_type=job.model_type,
                    weights_url=weights_url,
                    replicate_model_version=version,
                    training_job_id=job.id,
                    parent_model_id=job.parent_lora_model_id,
                )
                if lora_model is None:
                    # The job still completes as SUCCEEDED (the weights exist
                    # on Replicate); the missing record is surfaced in the logs.
                    logger.error(
                        "Training job %s succeeded but the LoRA model record could "
                        "not be created; output_lora_model_id will be null",
                        job.id,
                    )

                updated_job = await self.repository.update(
                    job.id,
                    TrainingJobsUpdate(
                        status=TrainingJobStatus.SUCCEEDED.value,
                        completed_at=datetime.now(timezone.utc),
                        progress=Decimal("100"),
                        output_weights_url=weights_url,
                        output_lora_model_id=lora_model.id if lora_model else None,
                    ),
                )
                job = self._updated_job_or_fallback(
                    job,
                    updated_job,
                    status=TrainingJobStatus.SUCCEEDED.value,
                    completed_at=datetime.now(timezone.utc),
                    progress=Decimal("100"),
                    output_weights_url=weights_url,
                    output_lora_model_id=lora_model.id if lora_model else None,
                )

                logger.info("Training completed successfully for job %s", job.id)

            elif status == "failed":
                error = payload.get("error", "Unknown error")
                updated_job = await self.repository.update(
                    job.id,
                    TrainingJobsUpdate(
                        status=TrainingJobStatus.FAILED.value,
                        completed_at=datetime.now(timezone.utc),
                        error_message=str(error),
                    ),
                )
                job = self._updated_job_or_fallback(
                    job,
                    updated_job,
                    status=TrainingJobStatus.FAILED.value,
                    completed_at=datetime.now(timezone.utc),
                    error_message=str(error),
                )

                logger.error("Training failed for job %s: %s", job.id, error)

            elif status in {"canceled", "cancelled"}:
                updated_job = await self.repository.update(
                    job.id,
                    TrainingJobsUpdate(
                        status=TrainingJobStatus.CANCELLED.value,
                        completed_at=datetime.now(timezone.utc),
                    ),
                )
                job = self._updated_job_or_fallback(
                    job,
                    updated_job,
                    status=TrainingJobStatus.CANCELLED.value,
                    completed_at=datetime.now(timezone.utc),
                )

            else:
                logger.info("Ignoring unsupported training webhook status: %s", status)
                return None

            return job

        except Exception as e:
            logger.error("Error handling training webhook: %s", e, exc_info=True)
            return None

    async def get_job(self, job_id: UUID, user_id: UUID) -> Optional[TrainingJobs]:
        """Get a training job by ID (validates user ownership)"""
        job = await self.repository.get_by_id(job_id)

        if not job or job.user_id != user_id:
            return None

        return job

    async def list_user_jobs(
        self, user_id: UUID, limit: int = 50
    ) -> List[TrainingJobs]:
        """List all training jobs for a user"""
        return await self.repository.get_by_user(user_id, limit)

    @staticmethod
    def _get_training_sync(replicate_training_id: str) -> dict:
        """Blocking GET of a Replicate training; call via _fetch_training_payload."""
        response = http_requests.get(
            f"https://api.replicate.com/v1/trainings/{replicate_training_id}",
            headers={"Authorization": f"Bearer {settings.replicate_api_token}"},
            timeout=15,
        )
        response.raise_for_status()
        return response.json()

    async def _fetch_training_payload(self, replicate_training_id: str) -> dict:
        """Fetch a training's current state from Replicate without blocking.

        The payload has the same shape as a webhook body, so both the poller
        and the manual sync feed it straight into handle_webhook().
        """
        return await asyncio.to_thread(self._get_training_sync, replicate_training_id)

    async def poll_training_status(
        self,
        replicate_training_id: str,
        user_id: UUID,
        poll_interval: int = 60,
        max_polls: int = 60,
    ) -> None:
        """
        Background poller: checks Replicate every *poll_interval* seconds.

        Stops when the job reaches a terminal state **or** after *max_polls*
        attempts (default 60 × 60 s = 1 hour).  After that, status is
        reconciled on server restart or when the user opens My Jobs.
        """
        from app.services.sse_broker import sse_broker

        logger.info(
            "Poller started: training %s (user %s, every %ds, max %d polls)",
            replicate_training_id,
            user_id,
            poll_interval,
            max_polls,
        )

        for attempt in range(1, max_polls + 1):
            await asyncio.sleep(poll_interval)

            try:
                payload = await self._fetch_training_payload(replicate_training_id)

                rep_status = (payload.get("status") or "").lower()
                logger.info(
                    "Poll %d/%d: training %s status=%s",
                    attempt,
                    max_polls,
                    replicate_training_id,
                    rep_status,
                )

                job = await self.handle_webhook(payload)

                if job is not None:
                    await sse_broker.publish(
                        user_id=user_id,
                        event=build_training_update_event(job),
                    )

                if rep_status in {"succeeded", "failed", "canceled", "cancelled"}:
                    logger.info(
                        "Poller done: training %s -> %s",
                        replicate_training_id,
                        rep_status,
                    )
                    return

            except Exception as exc:
                logger.warning(
                    "Poll error for training %s: %s", replicate_training_id, exc
                )

        logger.info(
            "Poller timed out after %d polls for training %s; "
            "status will be reconciled on next server start or page visit",
            max_polls,
            replicate_training_id,
        )

    async def sync_training_from_replicate(
        self, replicate_training_id: str
    ) -> Optional[TrainingJobs]:
        """
        One-shot check: fetch current status from Replicate and update the DB.

        Used by startup recovery and on-demand refresh (My Jobs page).
        Returns the updated job, or None if the job wasn't found or unchanged.
        """
        try:
            payload = await self._fetch_training_payload(replicate_training_id)
            return await self.handle_webhook(payload)
        except Exception as exc:
            logger.warning("Sync error for training %s: %s", replicate_training_id, exc)
            return None

    async def reconcile_pending_jobs(self) -> None:
        """
        Reconcile all non-terminal jobs against Replicate.

        Called on server startup and can be called on-demand. Queries the
        table directly because the repository has no get-by-status method.
        """
        all_statuses = [s.value for s in TrainingJobStatus]
        non_terminal = [s for s in all_statuses if s not in TERMINAL_JOB_STATUSES]

        for status_val in non_terminal:
            try:
                result = (
                    self.repository.client.table(self.repository.table_name)
                    .select("*")
                    .eq("status", status_val)
                    .execute()
                )

                if not result.data:
                    continue

                for row in result.data:
                    rid = row.get("replicate_training_id")
                    if not rid:
                        continue
                    job = await self.sync_training_from_replicate(rid)
                    if job:
                        logger.info("Reconciled job %s -> %s", rid, job.status)
            except Exception as exc:
                logger.warning("Reconcile error for status %s: %s", status_val, exc)

    async def cancel_job(self, job_id: UUID, user_id: UUID) -> Optional[TrainingJobs]:
        """Cancel a pending or running training job"""
        job = await self.get_job(job_id, user_id)

        if not job:
            return None

        # Can only cancel pending or processing jobs
        if job.status not in [
            TrainingJobStatus.PENDING.value,
            TrainingJobStatus.QUEUED.value,
            TrainingJobStatus.PROCESSING.value,
        ]:
            return None

        # Cancel on Replicate if training has started
        if job.replicate_training_id and self._client:
            try:
                await asyncio.to_thread(
                    self._client.trainings.cancel, job.replicate_training_id
                )
            except Exception as e:
                logger.warning("Could not cancel Replicate training: %s", e)

        # Update status
        updated_job = await self.repository.update(
            job_id,
            TrainingJobsUpdate(
                status=TrainingJobStatus.CANCELLED.value,
                completed_at=datetime.now(timezone.utc),
            ),
        )

        return self._updated_job_or_fallback(
            job,
            updated_job,
            status=TrainingJobStatus.CANCELLED.value,
            completed_at=datetime.now(timezone.utc),
        )


# Singleton instance
training_service = TrainingService()
