import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from PIL import Image
import torch
from decimal import Decimal
from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.clip_service import (
    DOWNLOAD_USER_AGENT,
    ClipService,
    ImageDownloadError,
    reconcile_pending_clip_images,
)
from app.models.enum_types import PublicImageStatusEnum
from app.models.images_model import Images


class TestClipService:

    @pytest.fixture
    def mock_images_repo(self):
        """Mock images repository"""
        return AsyncMock()

    @pytest.fixture
    def mock_clip_model(self):
        """Mock CLIP model"""
        model = MagicMock()
        model.eval.return_value = None
        # Mock get_image_features to return normalized tensor
        mock_features = torch.randn(1, 512)
        mock_features = mock_features / mock_features.norm(dim=-1, keepdim=True)
        model.get_image_features.return_value = mock_features
        return model

    @pytest.fixture
    def mock_clip_processor(self):
        """Mock CLIP processor"""
        processor = MagicMock()
        processor.return_value = {"pixel_values": torch.randn(1, 3, 224, 224)}
        return processor

    @pytest.fixture
    def mock_whale_centroid(self):
        """Mock whale centroid tensor"""
        centroid = torch.randn(1, 512)
        return centroid / centroid.norm(dim=-1, keepdim=True)

    @pytest.fixture
    def clip_service(
        self,
        mock_images_repo,
        mock_clip_model,
        mock_clip_processor,
        mock_whale_centroid,
    ):
        """Create ClipService with mocked dependencies"""
        with (
            patch("app.services.clip_service.CLIPModel") as mock_model_class,
            patch("app.services.clip_service.CLIPProcessor") as mock_processor_class,
            patch("app.services.clip_service.torch.load") as mock_torch_load,
            patch("pathlib.Path.exists", return_value=True),
        ):

            mock_model_class.from_pretrained.return_value = mock_clip_model
            mock_processor_class.from_pretrained.return_value = mock_clip_processor
            mock_torch_load.return_value = mock_whale_centroid

            service = ClipService(images_repository=mock_images_repo)
            return service

    @pytest.fixture
    def sample_image(self):
        """Create a sample PIL image"""
        img = Image.new("RGB", (224, 224), color="blue")
        return img

    @pytest.mark.asyncio
    async def test_evaluate_image_passes_threshold(self, clip_service):
        """Test that an image passing the threshold returns correct score and status"""
        image_url = "https://example.com/whale.jpg"

        mock_embedding = torch.randn(1, 512)
        mock_embedding = mock_embedding / mock_embedding.norm(dim=-1, keepdim=True)

        with (
            patch.object(clip_service, "_load_image_from_url") as mock_load,
            patch.object(
                clip_service, "_compute_image_embedding", return_value=mock_embedding
            ) as mock_embed,
            patch.object(clip_service, "_compute_similarity", return_value=0.75),
        ):

            mock_load.return_value = Image.new("RGB", (224, 224), color="blue")

            score, passes = clip_service.evaluate_image(image_url)

            assert score == 0.75
            assert passes is True
            assert score >= clip_service.threshold
            mock_load.assert_called_once_with(image_url)
            mock_embed.assert_called_once()

    @pytest.mark.asyncio
    async def test_evaluate_image_fails_threshold(self, clip_service):
        """Test that an image failing the threshold returns correct score and status"""
        image_url = "https://example.com/not-whale.jpg"

        mock_embedding = torch.randn(1, 512)
        mock_embedding = mock_embedding / mock_embedding.norm(dim=-1, keepdim=True)

        with (
            patch.object(clip_service, "_load_image_from_url") as mock_load,
            patch.object(
                clip_service, "_compute_image_embedding", return_value=mock_embedding
            ) as mock_embed,
            patch.object(clip_service, "_compute_similarity", return_value=0.3),
        ):

            mock_load.return_value = Image.new("RGB", (224, 224), color="red")

            score, passes = clip_service.evaluate_image(image_url)

            assert score == 0.3
            assert passes is False
            assert score < clip_service.threshold
            mock_load.assert_called_once_with(image_url)
            mock_embed.assert_called_once()

    @pytest.mark.asyncio
    async def test_evaluate_and_update_image_success(
        self, clip_service, mock_images_repo
    ):
        """Test evaluating an image and updating the database with results"""
        image_id = uuid4()
        image_url = "https://example.com/whale.jpg"
        user_id = uuid4()

        mock_image = Images(
            id=image_id,
            file_path=image_url,
            image_type="uploaded",
            user_id=user_id,
            status=PublicImageStatusEnum.PENDING_CLIP,
            clip_score=None,
            clip_scored_at=None,
            clip_model_version=None,
            created_at=datetime.now(tz=ZoneInfo("UTC")),
            updated_at=datetime.now(tz=ZoneInfo("UTC")),
        )

        # Setup mock repository responses
        mock_images_repo.get_by_id.return_value = mock_image
        mock_images_repo.update.return_value = mock_image

        with patch.object(clip_service, "evaluate_image", return_value=(0.85, True)):
            score, status = await clip_service.evaluate_and_update_image(
                image_id, image_url
            )

            assert score == 0.85
            assert status == PublicImageStatusEnum.CLIP_PASSED

            mock_images_repo.get_by_id.assert_called_once_with(image_id)
            mock_images_repo.update.assert_called_once()
            update_call = mock_images_repo.update.call_args
            assert update_call[0][0] == image_id
            update_data = update_call[0][1]
            assert update_data.clip_score == Decimal("0.85")
            assert update_data.status == PublicImageStatusEnum.CLIP_PASSED
            assert update_data.clip_model_version == clip_service.clip_model_name
            assert update_data.clip_scored_at is not None

    def test_load_image_from_url_raises_image_download_error(self, clip_service):
        """Network/HTTP failures surface as ImageDownloadError with an honest UA."""
        with patch("app.services.clip_service.requests.get") as mock_get:
            mock_get.side_effect = ConnectionError("refused")

            with pytest.raises(ImageDownloadError):
                clip_service._load_image_from_url("https://example.com/x.jpg")

            assert mock_get.call_args.kwargs["headers"] == {
                "User-Agent": DOWNLOAD_USER_AGENT
            }

    @pytest.mark.asyncio
    async def test_evaluate_and_update_image_propagates_download_error(
        self, clip_service, mock_images_repo
    ):
        with patch.object(
            clip_service, "evaluate_image", side_effect=ImageDownloadError("gone")
        ):
            with pytest.raises(ImageDownloadError):
                await clip_service.evaluate_and_update_image(
                    uuid4(), "https://example.com/gone.jpg"
                )

        mock_images_repo.update.assert_not_called()


class TestReconcilePendingClipImages:

    def _repo_with_rows(self, rows):
        repo = MagicMock()
        query = MagicMock()
        repo.client.table.return_value = query
        for name in ("select", "eq", "is_", "gte"):
            getattr(query, name).return_value = query
        query.execute.return_value = MagicMock(data=rows)
        return repo, query

    @pytest.mark.asyncio
    @patch("app.services.clip_service.get_clip_service_instance")
    @patch("app.services.clip_service.ImagesRepository")
    async def test_only_unscored_recent_pending_rows_are_queried(
        self, mock_repo_cls, mock_get_instance
    ):
        """CLIP_FAILED is a final verdict: only PENDING_CLIP rows with a null
        clip_scored_at, younger than the age cutoff, are re-scored."""
        repo, query = self._repo_with_rows(
            [{"id": "img-1", "file_path": "https://example.com/1.jpg"}]
        )
        mock_repo_cls.return_value = repo
        clip_svc = MagicMock()
        clip_svc.evaluate_and_update_image = AsyncMock(
            return_value=(0.9, PublicImageStatusEnum.CLIP_PASSED)
        )
        mock_get_instance.return_value = clip_svc

        await reconcile_pending_clip_images()

        query.eq.assert_called_once_with(
            "status", PublicImageStatusEnum.PENDING_CLIP.value
        )
        query.is_.assert_called_once_with("clip_scored_at", "null")
        assert query.gte.call_args.args[0] == "created_at"
        clip_svc.evaluate_and_update_image.assert_awaited_once_with(
            image_id="img-1", image_url="https://example.com/1.jpg"
        )

    @pytest.mark.asyncio
    @patch("app.services.clip_service.get_clip_service_instance")
    @patch("app.services.clip_service.ImagesRepository")
    async def test_model_not_loaded_when_nothing_pending(
        self, mock_repo_cls, mock_get_instance
    ):
        repo, _ = self._repo_with_rows([])
        mock_repo_cls.return_value = repo

        await reconcile_pending_clip_images()

        mock_get_instance.assert_not_called()
