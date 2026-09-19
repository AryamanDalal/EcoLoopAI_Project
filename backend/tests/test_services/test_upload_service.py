import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from app.models import Images, PublicImageStatusEnum, WhaleSpecies
from app.services.upload_service import UploadService


class TestUploadService:

    @pytest.fixture
    def mock_images_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_uploaded_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_species_repo(self):
        return AsyncMock()

    @pytest.fixture
    def mock_storage_service(self):
        storage = MagicMock()
        storage.upload_user_image = AsyncMock()
        return storage

    @pytest.fixture
    def mock_clip_service(self):
        clip_service = MagicMock()
        clip_service.evaluate_and_update_image = AsyncMock()
        return clip_service

    @pytest.fixture
    def upload_service(
        self,
        mock_images_repo,
        mock_uploaded_repo,
        mock_species_repo,
        mock_storage_service,
    ):
        return UploadService(
            images_repo=mock_images_repo,
            uploaded_repo=mock_uploaded_repo,
            species_repo=mock_species_repo,
            storage_service=mock_storage_service,
        )

    def _build_uploaded_image(
        self, sample_image, *, image_id: UUID, user_id: UUID, public_url: str
    ) -> Images:
        payload = {
            **sample_image,
            "id": image_id,
            "image_type": "uploaded",
            "user_id": user_id,
            "file_path": public_url,
            "status": PublicImageStatusEnum.PENDING_CLIP,
        }
        return Images.model_validate(payload)

    @pytest.mark.asyncio
    async def test_handle_upload_returns_clip_passed(
        self,
        upload_service,
        mock_images_repo,
        mock_uploaded_repo,
        mock_species_repo,
        mock_storage_service,
        mock_clip_service,
        sample_image,
        sample_whale_species,
    ):
        user_id = uuid4()
        image_id = uuid4()
        public_url = "https://example.com/uploads/whale.jpg"
        mock_storage_service.upload_user_image.return_value = public_url
        mock_species_repo.get_by_name.return_value = WhaleSpecies.model_validate(
            sample_whale_species
        )
        mock_images_repo.insert.return_value = self._build_uploaded_image(
            sample_image,
            image_id=image_id,
            user_id=user_id,
            public_url=public_url,
        )
        mock_uploaded_repo.insert.return_value = MagicMock()
        mock_clip_service.evaluate_and_update_image.return_value = (
            0.82,
            PublicImageStatusEnum.CLIP_PASSED,
        )

        result = await upload_service.handle_upload(
            user_id=user_id,
            filename="whale.jpg",
            file_bytes=b"image-bytes",
            content_type="image/jpeg",
            consent="creative_commons",
            notes="surface breach",
            species_id=None,
            species_name="Humpback Whale",
            clip_service=mock_clip_service,
        )

        assert result["image_id"] == image_id
        assert result["public_url"] == public_url
        assert result["status"] == PublicImageStatusEnum.CLIP_PASSED
        assert result["clip_score"] == 0.82
        assert "passed" in result["message"].lower()

        insert_payload = mock_images_repo.insert.await_args.args[0]
        assert insert_payload.status == PublicImageStatusEnum.PENDING_CLIP
        assert insert_payload.species_id == 1

        metadata_payload = mock_uploaded_repo.insert.await_args.args[0]
        assert metadata_payload.original_filename == "whale.jpg"
        assert metadata_payload.extra_metadata == {
            "consent": "creative_commons",
            "notes": "surface breach",
        }

        mock_clip_service.evaluate_and_update_image.assert_awaited_once_with(
            image_id=image_id,
            image_url=public_url,
        )

    @pytest.mark.asyncio
    async def test_handle_upload_returns_clip_failed(
        self,
        upload_service,
        mock_images_repo,
        mock_uploaded_repo,
        mock_storage_service,
        mock_clip_service,
        sample_image,
    ):
        user_id = uuid4()
        image_id = uuid4()
        public_url = "https://example.com/uploads/non-whale.jpg"
        mock_storage_service.upload_user_image.return_value = public_url
        mock_images_repo.insert.return_value = self._build_uploaded_image(
            sample_image,
            image_id=image_id,
            user_id=user_id,
            public_url=public_url,
        )
        mock_uploaded_repo.insert.return_value = MagicMock()
        mock_clip_service.evaluate_and_update_image.return_value = (
            0.22,
            PublicImageStatusEnum.CLIP_FAILED,
        )

        result = await upload_service.handle_upload(
            user_id=user_id,
            filename="non-whale.jpg",
            file_bytes=b"image-bytes",
            content_type="image/jpeg",
            consent="licensed",
            notes=None,
            species_id=2,
            species_name=None,
            clip_service=mock_clip_service,
        )

        assert result["status"] == PublicImageStatusEnum.CLIP_FAILED
        assert result["clip_score"] == 0.22
        assert "flagged" in result["message"].lower()

    @pytest.mark.asyncio
    async def test_handle_upload_marks_clip_failed_when_clip_errors(
        self,
        upload_service,
        mock_images_repo,
        mock_uploaded_repo,
        mock_storage_service,
        mock_clip_service,
        sample_image,
    ):
        """When CLIP evaluation itself raises, the image must be marked
        CLIP_FAILED rather than left PENDING_CLIP or given a fake passing
        score — see the "never fake a passing score" comment in
        UploadService.handle_upload."""
        user_id = uuid4()
        image_id = uuid4()
        public_url = "https://example.com/uploads/pending.jpg"
        mock_storage_service.upload_user_image.return_value = public_url
        mock_images_repo.insert.return_value = self._build_uploaded_image(
            sample_image,
            image_id=image_id,
            user_id=user_id,
            public_url=public_url,
        )
        mock_uploaded_repo.insert.return_value = MagicMock()
        mock_clip_service.evaluate_and_update_image.side_effect = RuntimeError(
            "model unavailable"
        )

        result = await upload_service.handle_upload(
            user_id=user_id,
            filename="pending.jpg",
            file_bytes=b"image-bytes",
            content_type="image/jpeg",
            consent="internal_use",
            notes=None,
            species_id=None,
            species_name=None,
            clip_service=mock_clip_service,
        )

        assert result["status"] == PublicImageStatusEnum.CLIP_FAILED
        assert result["clip_score"] is None
        assert "failed" in result["message"].lower()
        mock_images_repo.update.assert_awaited_once()
        update_call = mock_images_repo.update.await_args
        assert update_call.args[0] == image_id
        assert update_call.args[1].status == PublicImageStatusEnum.CLIP_FAILED

    @pytest.mark.asyncio
    async def test_handle_upload_rejects_unknown_species(
        self,
        upload_service,
        mock_species_repo,
        mock_storage_service,
    ):
        mock_species_repo.get_by_name.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await upload_service.handle_upload(
                user_id=uuid4(),
                filename="unknown.jpg",
                file_bytes=b"image-bytes",
                content_type="image/jpeg",
                consent="creative_commons",
                notes=None,
                species_id=None,
                species_name="Unknown Whale",
            )

        assert exc_info.value.status_code == 404
        assert "unknown species" in exc_info.value.detail.lower()
        mock_storage_service.upload_user_image.assert_not_called()
