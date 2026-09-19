import pytest
from unittest.mock import MagicMock

from app.services.supabase_storage_service import SupabaseStorageService


class TestSupabaseStorageService:
    @pytest.fixture
    def mock_supabase_client(self):
        """Create a mock Supabase client"""
        mock_client = MagicMock()

        mock_storage = MagicMock()
        mock_bucket = MagicMock()

        mock_client.storage = mock_storage
        mock_storage.from_.return_value = mock_bucket

        return mock_client, mock_bucket

    @pytest.fixture
    def storage_service(self, mock_supabase_client):
        """Create SupabaseStorageService with mocked client"""
        mock_client, _ = mock_supabase_client
        service = SupabaseStorageService()
        service.client = mock_client
        # Skip bucket verification in tests
        service._bucket_verified = True
        return service

    def test_get_file_path(self, storage_service):
        """Test _get_file_path generates correct path with UUID"""
        folder = "generated"
        filename = "test_image.jpg"

        result = storage_service._get_file_path(folder, filename)

        assert result.startswith(f"{folder}/")
        assert result.endswith(".jpg")

    def test_get_file_path_preserves_extension(self, storage_service):
        """Test that file extension is preserved"""
        extensions = [".jpg", ".png", ".gif", ".webp"]

        for ext in extensions:
            result = storage_service._get_file_path("test", f"image{ext}")
            assert result.endswith(ext)

    def test_get_file_path_defaults_to_jpg(self, storage_service):
        """Test that files without extension default to .jpg"""
        result = storage_service._get_file_path("test", "image_no_extension")

        assert result.endswith(".jpg")

    def test_convert_url_for_client_localhost(self, storage_service):
        """Test URL conversion from Docker to localhost"""
        docker_url = "http://host.docker.internal:54321/storage/v1/object/image.jpg"

        result = storage_service._convert_url_for_client(docker_url)

        assert "localhost" in result
        assert "host.docker.internal" not in result
        assert result == "http://localhost:54321/storage/v1/object/image.jpg"

    def test_convert_url_for_client_no_change(self, storage_service):
        """Test URL conversion leaves non-Docker URLs unchanged"""
        public_url = "https://example.com/storage/image.jpg"

        result = storage_service._convert_url_for_client(public_url)

        assert result == public_url

    def test_convert_url_for_client_relative_path(self, storage_service):
        """Relative storage URLs should be expanded to the Supabase origin."""
        relative_url = "/storage/v1/object/public/Images/generated/test.jpg"

        result = storage_service._convert_url_for_client(relative_url)

        assert result.startswith("http")
        assert result.endswith("/storage/v1/object/public/Images/generated/test.jpg")

    @pytest.mark.asyncio
    async def test_upload_generated_image_success(
        self, storage_service, mock_supabase_client
    ):
        """Test successful image upload"""
        _, mock_bucket = mock_supabase_client

        mock_bucket.upload.return_value = {"path": "generated/test.jpg"}
        mock_bucket.get_public_url.return_value = (
            "http://localhost:54321/storage/v1/object/public/Images/generated/test.jpg"
        )

        image_data = b"fake image data"
        filename = "test_image.jpg"

        result = await storage_service.upload_generated_image(image_data, filename)

        assert result is not None
        assert "localhost" in result
        assert "/object/public/Images/generated/test.jpg" in result
        mock_bucket.upload.assert_called_once()
        mock_bucket.get_public_url.assert_called_once()

    @pytest.mark.asyncio
    async def test_upload_generated_image_failure(
        self, storage_service, mock_supabase_client
    ):
        """Test image upload failure handling"""
        _, mock_bucket = mock_supabase_client

        mock_bucket.upload.side_effect = Exception("Upload failed")

        image_data = b"fake image data"
        filename = "test_image.jpg"

        result = await storage_service.upload_generated_image(image_data, filename)

        assert result is None

    @pytest.mark.asyncio
    async def test_upload_generated_image_content_type(
        self, storage_service, mock_supabase_client
    ):
        """Test that correct content type is set during upload"""
        _, mock_bucket = mock_supabase_client

        mock_bucket.upload.return_value = {"path": "generated/test.png"}
        mock_bucket.get_public_url.return_value = (
            "http://localhost:54321/storage/v1/object/public/Images/generated/test.png"
        )

        image_data = b"fake png data"
        filename = "test_image.png"

        await storage_service.upload_generated_image(image_data, filename)

        call_args = mock_bucket.upload.call_args
        assert call_args[1]["file_options"]["content-type"] == "image/png"

    def test_ensure_bucket_ready_creates_missing_bucket(
        self, storage_service, mock_supabase_client
    ):
        """A missing bucket is created public; an existing one is left alone."""
        mock_client, _ = mock_supabase_client
        mock_client.storage.list_buckets.return_value = [{"name": "other"}]
        mock_client.storage.create_bucket.return_value = MagicMock(error=None)

        assert storage_service.ensure_bucket_ready(force=True) is True
        mock_client.storage.create_bucket.assert_called_once_with(
            "Images", options={"public": True}
        )

        mock_client.storage.create_bucket.reset_mock()
        mock_client.storage.list_buckets.return_value = [{"name": "training-files"}]
        assert storage_service.ensure_training_bucket_ready(force=True) is True
        mock_client.storage.create_bucket.assert_not_called()

    @pytest.mark.asyncio
    async def test_upload_training_images_zip_returns_signed_url(
        self, storage_service, mock_supabase_client
    ):
        _, mock_bucket = mock_supabase_client
        storage_service._training_bucket_verified = True
        mock_bucket.create_signed_url.return_value = {
            "signedURL": "https://example.com/storage/v1/object/sign/training-files/u/j.zip?token=abc"
        }

        result = await storage_service.upload_training_images_zip(
            zip_data=b"zip", user_id="u", job_id="j"
        )

        assert result is not None
        assert "sign/training-files/u/j.zip" in result
        mock_bucket.upload.assert_called_once()
        assert mock_bucket.upload.call_args.kwargs["path"] == "u/j.zip"

    def test_get_content_type_jpg(self, storage_service):
        """Test content type detection for JPG files"""
        assert storage_service._get_content_type("image.jpg") == "image/jpeg"
        assert storage_service._get_content_type("image.jpeg") == "image/jpeg"

    def test_get_content_type_unknown(self, storage_service):
        """Test content type for unknown file types"""
        assert (
            storage_service._get_content_type("file.unknown")
            == "application/octet-stream"
        )

    def test_get_content_type_case_insensitive(self, storage_service):
        """Test content type detection is case-insensitive"""
        assert storage_service._get_content_type("IMAGE.JPG") == "image/jpeg"
        assert storage_service._get_content_type("IMAGE.PNG") == "image/png"

    def test_bucket_name_initialization(self, storage_service):
        """Test that bucket name is correctly initialized"""
        assert storage_service.bucket_name == "Images"
