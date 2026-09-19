"""CLIP-based whale-content moderation for uploaded, generated and training images.

Every image entering the ``images`` table starts as ``PENDING_CLIP``; this
service scores it (cosine similarity between the CLIP image embedding and a
precomputed whale-species centroid, see scripts/create_whale_centroid.py) and
sets ``CLIP_PASSED`` or ``CLIP_FAILED``. A below-threshold score is a final
verdict, not an error: it sets ``clip_scored_at``, which is how the startup
reconciliation tells "never scored" apart from "scored and rejected".

The model (~600 MB, downloaded to the HuggingFace cache on first use) is loaded
once per process via ``get_clip_service_instance``. Inference and the image
download are blocking, so the async entry points run them in a worker thread.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from logging import getLogger
from typing import Optional
from uuid import UUID

import requests
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from app.config import BASE_DIR
from app.db.supabase import SupabaseImagesRepository as ImagesRepository
from app.models.enum_types import PublicImageStatusEnum
from app.models.images_model import ImagesUpdate

logger = getLogger(__name__)

CLIP_MODEL_NAME = "openai/clip-vit-base-patch32"
CLIP_THRESHOLD = 0.5
CLIP_CENTROID_PATH = "whale_species_centroid.pt"
CLIP_DEVICE = "cpu"
# Honest client identification for image hosts; the previous browser-UA spoof
# is gone, so hosts that block scripted fetches will fail with a clear 403.
DOWNLOAD_USER_AGENT = "EcoLoop-CLIP/1.0"
DOWNLOAD_TIMEOUT_SECONDS = 30
# Startup reconciliation ignores pending rows older than this: their storage
# object is most likely gone, and retrying them on every boot only adds noise.
RECONCILE_MAX_AGE = timedelta(days=7)


class ImageDownloadError(ValueError):
    """The image bytes could not be fetched or decoded from the given URL."""


class ClipService:
    """Scores images against the whale-species centroid and persists the result."""

    def __init__(self, images_repository: Optional[ImagesRepository] = None):
        self.images_repository = images_repository or ImagesRepository()
        self.threshold = CLIP_THRESHOLD
        self.device = CLIP_DEVICE
        self.clip_model_name = CLIP_MODEL_NAME

        logger.info("Initializing CLIP service on device: %s", self.device)

        self.model = CLIPModel.from_pretrained(CLIP_MODEL_NAME).to(self.device)  # type: ignore
        self.processor = CLIPProcessor.from_pretrained(CLIP_MODEL_NAME)
        self.model.eval()

        centroid_path = BASE_DIR / CLIP_CENTROID_PATH
        if not centroid_path.exists():
            raise FileNotFoundError(
                f"Whale species centroid not found at {centroid_path}. "
                "Please run scripts/create_whale_centroid.py first."
            )

        self.whale_centroid = torch.load(
            centroid_path, map_location=self.device, weights_only=True
        )
        logger.info("Loaded whale centroid from %s", centroid_path)
        logger.info("CLIP service initialized with threshold=%s", self.threshold)

    def _load_image_from_url(self, image_url: str) -> Image.Image:
        """Download and decode an image; raises ImageDownloadError on any failure."""
        try:
            response = requests.get(
                image_url,
                timeout=DOWNLOAD_TIMEOUT_SECONDS,
                headers={"User-Agent": DOWNLOAD_USER_AGENT},
            )
            response.raise_for_status()
            return Image.open(BytesIO(response.content)).convert("RGB")
        except Exception as exc:
            logger.error("Failed to load image from URL %s: %s", image_url, exc)
            raise ImageDownloadError(f"Could not load image from URL: {exc}") from exc

    def _compute_image_embedding(self, image: Image.Image) -> torch.Tensor:
        """Return the L2-normalised CLIP image embedding."""
        with torch.no_grad():
            inputs = self.processor(images=image, return_tensors="pt")  # type: ignore
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            image_features = self.model.get_image_features(**inputs)
            image_features = image_features / image_features.norm(dim=-1, keepdim=True)
        return image_features

    def _compute_similarity(self, image_embedding: torch.Tensor) -> float:
        """Cosine similarity between an image embedding and the whale centroid."""
        normalized_centroid = self.whale_centroid / self.whale_centroid.norm(
            dim=-1, keepdim=True
        )
        similarity = torch.cosine_similarity(
            image_embedding, normalized_centroid, dim=-1
        )
        return similarity.item()

    def evaluate_image(self, image_url: str) -> tuple[float, bool]:
        """Blocking: download, embed and score one image.

        Returns ``(clip_score, passes_threshold)``. Call through
        :meth:`evaluate_and_update_image` (or ``asyncio.to_thread``) from async
        code so the event loop is not stalled by the download or the forward pass.
        """
        try:
            image = self._load_image_from_url(image_url)
            embedding = self._compute_image_embedding(image)
            score = self._compute_similarity(embedding)
            passes = score >= self.threshold
            logger.info("Image evaluation: score=%.4f, passes=%s", score, passes)
            return (score, passes)
        except Exception as exc:
            logger.error("Error evaluating image: %s", exc)
            raise

    async def evaluate_and_update_image(
        self, image_id: UUID, image_url: str
    ) -> tuple[float, PublicImageStatusEnum]:
        """Score an image and persist score, timestamp, model version and status.

        Returns ``(clip_score, new_status)``. Raises if the image cannot be
        fetched or scored, or if the ``images`` row does not exist; callers
        decide whether to mark the row ``CLIP_FAILED`` in that case.
        """
        try:
            score, passes = await asyncio.to_thread(self.evaluate_image, image_url)

            new_status = (
                PublicImageStatusEnum.CLIP_PASSED
                if passes
                else PublicImageStatusEnum.CLIP_FAILED
            )

            image = await self.images_repository.get_by_id(image_id)
            if not image:
                raise ValueError(f"Image with ID {image_id} not found")

            update_data = ImagesUpdate(
                clip_score=Decimal(str(score)),
                clip_scored_at=datetime.now(timezone.utc),
                clip_model_version=self.clip_model_name,
                status=new_status,
            )
            await self.images_repository.update(image_id, update_data)

            logger.info(
                "Updated image %s: score=%.4f, status=%s", image_id, score, new_status
            )
            return (score, new_status)

        except Exception as exc:
            logger.error("Error in evaluate_and_update_image: %s", exc)
            raise


_clip_service_instance: Optional[ClipService] = None


def get_clip_service_instance() -> ClipService:
    """Process-wide ClipService, created (and the model loaded) on first call."""
    global _clip_service_instance
    if _clip_service_instance is None:
        _clip_service_instance = ClipService()
    return _clip_service_instance


async def reconcile_pending_clip_images() -> None:
    """Score recent images whose CLIP evaluation never completed.

    Called on server startup. Only ``PENDING_CLIP`` rows with a null
    ``clip_scored_at`` that are younger than ``RECONCILE_MAX_AGE`` qualify: an
    interrupted evaluation leaves exactly that state, whereas ``CLIP_FAILED``
    rows are a final verdict (or a caller-recorded error) and are not retried.
    The CLIP model is only loaded when there is something to score.
    """
    repo = ImagesRepository()
    cutoff = (datetime.now(timezone.utc) - RECONCILE_MAX_AGE).isoformat()

    try:
        result = (
            repo.client.table(repo.table_name)
            .select("id, file_path")
            .eq("status", PublicImageStatusEnum.PENDING_CLIP.value)
            .is_("clip_scored_at", "null")
            .gte("created_at", cutoff)
            .execute()
        )
    except Exception as exc:
        logger.warning("CLIP reconciliation query error: %s", exc)
        return

    rows = result.data or []
    if not rows:
        logger.info("CLIP reconciliation: nothing pending")
        return

    logger.info("CLIP reconciliation: found %d unscored pending images", len(rows))

    try:
        clip_svc = await asyncio.to_thread(get_clip_service_instance)
    except Exception as exc:
        logger.warning("CLIP reconciliation skipped, service unavailable: %s", exc)
        return

    for row in rows:
        image_id = row["id"]
        try:
            score, new_status = await clip_svc.evaluate_and_update_image(
                image_id=image_id,
                image_url=row["file_path"],
            )
            logger.info(
                "CLIP reconciled image %s: score=%.4f status=%s",
                image_id,
                score,
                new_status,
            )
        except Exception as img_exc:
            logger.warning(
                "CLIP reconciliation failed for image %s: %s", image_id, img_exc
            )
