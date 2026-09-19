"""Supabase Storage access for images, LoRA weights and training archives.

Two buckets: ``Images`` (uploads, generated images, cached LoRA weights,
training images; public URLs are stored in ``images.file_path``) and
``training-files`` (per-job ZIP archives handed to Replicate via signed URL).
``_convert_url_for_client`` rewrites Docker-internal hosts so URLs stored during
local development are reachable from the browser.
"""

import uuid
from logging import getLogger
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

from supabase import Client

from app.core.request_context import get_request_id
from app.core.settings import settings
from app.db.session import supabase

logger = getLogger(__name__)


class SupabaseStorageService:
    """Uploads to the two Supabase Storage buckets and returns client-usable URLs."""

    def __init__(self):
        self.client: Client = supabase
        self.bucket_name = "Images"
        self.training_bucket = "training-files"
        self._bucket_verified = False
        self._training_bucket_verified = False

    def _get_file_path(self, folder: str, filename: str) -> str:
        ext = Path(filename).suffix or ".jpg"
        unique_name = f"{uuid.uuid4()}{ext}"
        return f"{folder}/{unique_name}"

    def _convert_url_for_client(self, url: str) -> str:
        """
        Convert internal URLs to client-accessible URLs based on environment.

        In development with Docker, converts host.docker.internal to localhost.
        In production, returns URL as-is (assumes proper DNS/networking).
        """
        normalized = url
        parsed = urlparse(url)

        if parsed.scheme == "" and parsed.netloc == "":
            normalized = urljoin(
                f"{settings.supabase_url.rstrip('/')}/", url.lstrip("/")
            )

        if settings.environment == "development":
            if "host.docker.internal" in normalized:
                return normalized.replace("host.docker.internal", "localhost")
            # Also handle 127.0.0.1 to localhost for consistency
            if "127.0.0.1" in normalized:
                return normalized.replace("127.0.0.1", "localhost")
        return normalized

    def _upload_and_get_public_url(
        self,
        folder: str,
        image_data: bytes,
        original_filename: str,
    ) -> Optional[str]:
        try:
            if not self.ensure_bucket_ready():
                return None
            file_path = self._get_file_path(folder, original_filename)

            bucket = self.client.storage.from_(self.bucket_name)
            bucket.upload(
                path=file_path,
                file=image_data,
                file_options={
                    "content-type": self._get_content_type(original_filename),
                },
            )
            public_url = bucket.get_public_url(file_path)
            normalized_url = self._convert_url_for_client(public_url)
            logger.info(
                "Stored object in bucket=%s path=%s request_id=%s",
                self.bucket_name,
                file_path,
                get_request_id(),
            )
            return normalized_url

        except Exception as e:
            logger.error(
                "Error uploading image to storage bucket=%s request_id=%s: %s",
                self.bucket_name,
                get_request_id(),
                e,
            )
            return None

    async def upload_generated_image(
        self,
        image_data: bytes,
        original_filename: str,
    ) -> Optional[str]:
        return self._upload_and_get_public_url(
            "generated", image_data, original_filename
        )

    async def upload_user_image(
        self,
        image_data: bytes,
        original_filename: str,
    ) -> Optional[str]:
        return self._upload_and_get_public_url("uploads", image_data, original_filename)

    def _ensure_bucket(self, bucket_name: str) -> bool:
        """Create ``bucket_name`` as a public bucket if it does not exist yet.

        Only creates; an existing bucket's visibility is never changed.
        """
        try:
            response = self.client.storage.list_buckets()
            buckets = getattr(response, "data", response) or []
            bucket_names = set()
            for bucket in buckets:
                if isinstance(bucket, dict):
                    name = bucket.get("name")
                else:
                    name = getattr(bucket, "name", None)
                if name:
                    bucket_names.add(name)
            if bucket_name not in bucket_names:
                create_response = self.client.storage.create_bucket(
                    bucket_name,
                    options={"public": True},
                )
                error = getattr(create_response, "error", None)
                if error:
                    logger.error(
                        "Failed to create storage bucket '%s': %s", bucket_name, error
                    )
                    return False
                logger.info("Created storage bucket: %s", bucket_name)
            return True
        except Exception as exc:
            logger.error("Unable to verify storage bucket '%s': %s", bucket_name, exc)
            return False

    def ensure_bucket_ready(self, *, force: bool = False) -> bool:
        """Create the image bucket if needed; the result is cached per process."""
        if self._bucket_verified and not force:
            return True
        self._bucket_verified = self._ensure_bucket(self.bucket_name)
        return self._bucket_verified

    def ensure_training_bucket_ready(self, *, force: bool = False) -> bool:
        """Create the training bucket if needed; the result is cached per process."""
        if self._training_bucket_verified and not force:
            return True
        self._training_bucket_verified = self._ensure_bucket(self.training_bucket)
        return self._training_bucket_verified

    def _get_content_type(self, filename: str) -> str:
        """Determine content type from filename"""
        ext = Path(filename).suffix.lower()
        content_types = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
            ".safetensors": "application/octet-stream",
            ".zip": "application/octet-stream",
        }
        return content_types.get(ext, "application/octet-stream")

    async def upload_lora_weights(
        self,
        weights_data: bytes,
        user_id: str,
        model_name: str,
    ) -> Optional[str]:
        """
        Upload LoRA weights to storage.

        Args:
            weights_data: Raw bytes of the .safetensors file
            user_id: User ID for organizing storage
            model_name: Name of the model (used in path)

        Returns:
            Public URL of the uploaded file
        """
        folder = f"lora_weights/{user_id}"
        filename = f"{model_name}.safetensors"
        return self._upload_and_get_public_url(folder, weights_data, filename)

    async def upload_training_images_zip(
        self,
        zip_data: bytes,
        user_id: str,
        job_id: str,
    ) -> Optional[str]:
        """
        Upload training images ZIP file to storage.

        Args:
            zip_data: Raw bytes of the ZIP file
            user_id: User ID for organizing storage
            job_id: Training job ID

        Returns:
            Signed URL (7-day expiry) of the uploaded ZIP file
        """
        try:
            if not self.ensure_training_bucket_ready():
                logger.error("Training bucket not available")
                return None

            file_path = f"{user_id}/{job_id}.zip"

            self.client.storage.from_(self.training_bucket).upload(
                path=file_path,
                file=zip_data,
                file_options={"content-type": "application/zip"},
            )

            # A signed URL is returned even though the bucket is created public:
            # Replicate fetches the archive server-side, and a signed URL keeps
            # working if the bucket is later made private.
            signed_url_response = self.client.storage.from_(
                self.training_bucket
            ).create_signed_url(
                path=file_path,
                expires_in=60 * 60 * 24 * 7,
            )

            signed_url = signed_url_response["signedURL"]
            return self._convert_url_for_client(signed_url)

        except Exception as e:
            logger.error("Error uploading ZIP to training bucket: %s", e)
            return None

    async def upload_training_image(
        self,
        image_data: bytes,
        user_id: str,
        job_id: str,
        original_filename: str,
    ) -> Optional[str]:
        """
        Upload a single training image to storage.

        Args:
            image_data: Raw bytes of the image
            user_id: User ID for organizing storage
            job_id: Training job ID
            original_filename: Original filename (for extension)

        Returns:
            Public URL of the uploaded image
        """
        folder = f"training_images/{user_id}/{job_id}"
        return self._upload_and_get_public_url(folder, image_data, original_filename)


supabase_storage = SupabaseStorageService()
