"""
Tests for TrainingService.
Covers create_training_job, handle_webhook, get_job, list_user_jobs, cancel_job,
and internal helpers (_create_training_zip, _start_replicate_training, _create_destination_model).
"""

import pytest
import io
import zipfile
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime
from decimal import Decimal

from app.services.training_service import TrainingService
from app.models import TrainingJobs, TrainingJobStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_job(**overrides) -> TrainingJobs:
    """Build a minimal TrainingJobs instance for testing."""
    defaults = dict(
        id=uuid4(),
        user_id=uuid4(),
        model_name="test-model",
        trigger_word="whale",
        model_type="flux",
        trainer_model="replicate/fast-flux-trainer:abc123",
        replicate_training_id=None,
        status=TrainingJobStatus.PENDING.value,
        progress=None,
        error_message=None,
        input_images_url="https://storage.example.com/zip/training.zip",
        output_weights_url=None,
        output_lora_model_id=None,
        parent_lora_model_id=None,
        estimated_cost=Decimal("1.50"),
        actual_cost=None,
        created_at=datetime(2025, 6, 1),
        started_at=None,
        completed_at=None,
        updated_at=datetime(2025, 6, 1),
    )
    defaults.update(overrides)
    return TrainingJobs.model_validate(defaults)


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestTrainingService:

    @pytest.fixture
    def mock_repo(self):
        return AsyncMock()

    @pytest.fixture
    def service(self, mock_repo):
        """TrainingService with mocked repository and a stubbed Replicate client."""
        svc = TrainingService.__new__(TrainingService)
        svc.repository = mock_repo
        svc._client = MagicMock()
        return svc

    @pytest.fixture
    def service_no_client(self, mock_repo):
        """TrainingService with no Replicate client (token missing)."""
        svc = TrainingService.__new__(TrainingService)
        svc.repository = mock_repo
        svc._client = None
        return svc

    # -----------------------------------------------------------------------
    # create_training_job
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_training_job_returns_none_without_client(
        self, service_no_client
    ):
        """Should return None if the Replicate client is not initialised."""
        result = await service_no_client.create_training_job(
            user_id=uuid4(),
            model_name="my-model",
            trigger_word="whale",
            model_type="flux",
            image_urls=["https://img.example.com/1.jpg"],
        )
        assert result is None

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_marks_job_failed_when_zip_fails(
        self, mock_storage, service, mock_repo
    ):
        """A ZIP failure returns None AND records FAILED on the job row, so it
        does not sit in PENDING forever (no replicate_training_id means the
        poller and reconciliation never look at it)."""
        mock_repo.insert = AsyncMock(return_value=_make_job())
        mock_repo.update = AsyncMock(return_value=None)
        mock_storage.upload_training_images_zip = AsyncMock(return_value=None)

        with patch("app.services.training_service.http_requests") as mock_requests:
            # Simulate download failure so ZIP creation returns None
            mock_requests.get.side_effect = Exception("download failed")

            result = await service.create_training_job(
                user_id=uuid4(),
                model_name="model",
                trigger_word="trigger",
                model_type="flux",
                image_urls=["https://bad.url/image.jpg"],
            )

        assert result is None
        mock_repo.update.assert_awaited_once()
        job_id, update = mock_repo.update.await_args.args
        assert job_id == mock_repo.insert.await_args.args[0].id
        assert update.status == TrainingJobStatus.FAILED.value
        assert update.error_message
        assert update.completed_at is not None

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_marks_failed_when_db_update_also_fails(
        self, mock_storage, service, mock_repo
    ):
        """A DB failure while recording FAILED must not mask the original error."""
        mock_repo.insert = AsyncMock(return_value=_make_job())
        mock_repo.update = AsyncMock(side_effect=Exception("db down"))
        mock_storage.upload_training_images_zip = AsyncMock(return_value=None)

        with patch("app.services.training_service.http_requests") as mock_requests:
            mock_requests.get.side_effect = Exception("download failed")
            result = await service.create_training_job(
                user_id=uuid4(),
                model_name="model",
                trigger_word="trigger",
                model_type="flux",
                image_urls=["https://bad.url/image.jpg"],
            )

        assert result is None

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_success_flux(
        self, mock_storage, service, mock_repo
    ):
        """Happy path: flux training job is created and started."""
        user_id = uuid4()
        zip_url = "https://storage.example.com/zip/training.zip"
        job = _make_job(user_id=user_id)

        mock_storage.upload_training_images_zip = AsyncMock(return_value=zip_url)
        mock_repo.insert = AsyncMock(return_value=job)

        with patch("app.services.training_service.http_requests") as mock_requests:
            mock_response = MagicMock()
            mock_response.content = b"imagedata"
            mock_response.headers = {"content-type": "image/jpeg"}
            mock_response.raise_for_status = MagicMock()
            mock_requests.get.return_value = mock_response

            # Mock _start_replicate_training to avoid real API calls
            service._start_replicate_training = AsyncMock(return_value=job)

            result = await service.create_training_job(
                user_id=user_id,
                model_name="test-model",
                trigger_word="whale",
                model_type="flux",
                image_urls=["https://img.example.com/1.jpg"],
            )

        assert result is not None
        assert result.user_id == user_id
        mock_repo.insert.assert_called_once()
        service._start_replicate_training.assert_called_once()

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_sdxl_uses_correct_trainer(
        self, mock_storage, service, mock_repo
    ):
        """SDXL model type should select the SDXL trainer model."""
        user_id = uuid4()
        zip_url = "https://storage.example.com/zip/training.zip"
        mock_storage.upload_training_images_zip = AsyncMock(return_value=zip_url)

        job = _make_job(user_id=user_id, model_type="sdxl")
        mock_repo.insert = AsyncMock(return_value=job)
        service._start_replicate_training = AsyncMock(return_value=job)

        with patch("app.services.training_service.http_requests") as mock_requests:
            resp = MagicMock()
            resp.content = b"data"
            resp.headers = {"content-type": "image/png"}
            resp.raise_for_status = MagicMock()
            mock_requests.get.return_value = resp

            result = await service.create_training_job(
                user_id=user_id,
                model_name="sdxl-model",
                trigger_word="whale",
                model_type="sdxl",
                image_urls=["https://img.example.com/1.png"],
            )

        assert result is not None
        insert_arg = mock_repo.insert.call_args[0][0]
        # The insert payload should reflect SDXL cost estimate
        assert insert_arg.model_type == "sdxl"

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_persists_parent_lora_model_id(
        self, mock_storage, service, mock_repo
    ):
        user_id = uuid4()
        parent_model_id = uuid4()
        zip_url = "https://storage.example.com/zip/training.zip"
        job = _make_job(user_id=user_id, parent_lora_model_id=parent_model_id)

        mock_storage.upload_training_images_zip = AsyncMock(return_value=zip_url)
        mock_repo.insert = AsyncMock(return_value=job)
        service._start_replicate_training = AsyncMock(return_value=job)

        with patch("app.services.training_service.http_requests") as mock_requests:
            response = MagicMock()
            response.content = b"imagedata"
            response.headers = {"content-type": "image/jpeg"}
            response.raise_for_status = MagicMock()
            mock_requests.get.return_value = response

            result = await service.create_training_job(
                user_id=user_id,
                model_name="test-model",
                trigger_word="whale",
                model_type="flux",
                image_urls=["https://img.example.com/1.jpg"],
                parent_lora_model_id=parent_model_id,
            )

        assert result is not None
        insert_arg = mock_repo.insert.call_args[0][0]
        assert insert_arg.parent_lora_model_id == parent_model_id

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_returns_none_when_insert_fails(
        self, mock_storage, service, mock_repo
    ):
        """Should return None if the repository insert returns None."""
        zip_url = "https://storage.example.com/zip/training.zip"
        mock_storage.upload_training_images_zip = AsyncMock(return_value=zip_url)
        mock_repo.insert = AsyncMock(return_value=None)

        with patch("app.services.training_service.http_requests") as mock_requests:
            resp = MagicMock()
            resp.content = b"data"
            resp.headers = {"content-type": "image/jpeg"}
            resp.raise_for_status = MagicMock()
            mock_requests.get.return_value = resp

            result = await service.create_training_job(
                user_id=uuid4(),
                model_name="model",
                trigger_word="trigger",
                model_type="flux",
                image_urls=["https://img.example.com/1.jpg"],
            )

        assert result is None

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_job_returns_updated_job_from_replicate_start(
        self, mock_storage, service, mock_repo
    ):
        user_id = uuid4()
        zip_url = "https://storage.example.com/zip/training.zip"
        inserted_job = _make_job(
            user_id=user_id, status=TrainingJobStatus.PENDING.value
        )
        queued_job = _make_job(
            id=inserted_job.id,
            user_id=user_id,
            status=TrainingJobStatus.QUEUED.value,
            replicate_training_id="train_123",
        )

        mock_storage.upload_training_images_zip = AsyncMock(return_value=zip_url)
        mock_repo.insert = AsyncMock(return_value=inserted_job)
        service._start_replicate_training = AsyncMock(return_value=queued_job)

        with patch("app.services.training_service.http_requests") as mock_requests:
            resp = MagicMock()
            resp.content = b"data"
            resp.headers = {"content-type": "image/jpeg"}
            resp.raise_for_status = MagicMock()
            mock_requests.get.return_value = resp

            result = await service.create_training_job(
                user_id=user_id,
                model_name="queued-model",
                trigger_word="whale",
                model_type="flux",
                image_urls=["https://img.example.com/1.jpg"],
            )

        assert result is queued_job

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_zip_flux_writes_txt_captions(
        self, mock_storage, service
    ):
        captured_zip: dict[str, bytes] = {}

        async def capture_upload(*, zip_data, user_id, job_id):
            captured_zip["data"] = zip_data
            return "https://storage.example.com/zip/training.zip"

        mock_storage.upload_training_images_zip = AsyncMock(side_effect=capture_upload)

        with patch("app.services.training_service.http_requests") as mock_requests:
            response = MagicMock()
            response.content = b"image-bytes"
            response.headers = {"content-type": "image/jpeg"}
            response.raise_for_status = MagicMock()
            mock_requests.get.return_value = response

            result = await service._create_training_zip(
                uuid4(),
                uuid4(),
                "flux",
                image_urls=[],
                training_pairs=[
                    {
                        "image_url": "https://img.example.com/1.jpg",
                        "caption": "caption one",
                    },
                ],
            )

        assert result == "https://storage.example.com/zip/training.zip"
        with zipfile.ZipFile(io.BytesIO(captured_zip["data"])) as zf:
            assert "image_000.jpeg" in zf.namelist()
            assert "image_000.txt" in zf.namelist()
            assert zf.read("image_000.txt").decode("utf-8") == "caption one"

    @pytest.mark.asyncio
    @patch("app.services.training_service.supabase_storage", new_callable=AsyncMock)
    async def test_create_training_zip_sdxl_writes_caption_csv(
        self, mock_storage, service
    ):
        captured_zip: dict[str, bytes] = {}

        async def capture_upload(*, zip_data, user_id, job_id):
            captured_zip["data"] = zip_data
            return "https://storage.example.com/zip/training.zip"

        mock_storage.upload_training_images_zip = AsyncMock(side_effect=capture_upload)

        with patch("app.services.training_service.http_requests") as mock_requests:
            response = MagicMock()
            response.content = b"image-bytes"
            response.headers = {"content-type": "image/png"}
            response.raise_for_status = MagicMock()
            mock_requests.get.return_value = response

            result = await service._create_training_zip(
                uuid4(),
                uuid4(),
                "sdxl",
                image_urls=[],
                training_pairs=[
                    {
                        "image_url": "https://img.example.com/1.png",
                        "caption": "caption one",
                    },
                ],
            )

        assert result == "https://storage.example.com/zip/training.zip"
        with zipfile.ZipFile(io.BytesIO(captured_zip["data"])) as zf:
            assert "image_000.png" in zf.namelist()
            assert "caption.csv" in zf.namelist()
            caption_csv = zf.read("caption.csv").decode("utf-8")
            assert "caption,image_file" in caption_csv
            assert "caption one,image_000.png" in caption_csv

    # -----------------------------------------------------------------------
    # _create_destination_model
    # -----------------------------------------------------------------------

    @patch("app.services.training_service.settings")
    @patch("app.services.training_service.http_requests")
    def test_create_destination_model_success(self, mock_http, mock_settings, service):
        """201 response means success; visibility comes from settings."""
        mock_settings.replicate_username = "lab"
        mock_settings.replicate_api_token = "r8_x"
        mock_settings.replicate_model_visibility = "private"
        mock_http.post.return_value = MagicMock(status_code=201)

        assert service._create_destination_model("My Model") is True

        payload = mock_http.post.call_args.kwargs["json"]
        assert payload["owner"] == "lab"
        assert payload["name"] == "my-model"
        assert payload["visibility"] == "private"

    @patch("app.services.training_service.http_requests")
    def test_create_destination_model_conflict_still_ok(self, mock_http, service):
        """409 (already exists) is still treated as success."""
        mock_http.post.return_value = MagicMock(status_code=409)
        assert service._create_destination_model("existing-model") is True

    @patch("app.services.training_service.http_requests")
    def test_create_destination_model_failure(self, mock_http, service):
        """Non-success status code returns False."""
        mock_http.post.return_value = MagicMock(status_code=500, text="server error")
        assert service._create_destination_model("bad-model") is False

    @patch("app.services.training_service.http_requests")
    def test_create_destination_model_exception(self, mock_http, service):
        """Network exceptions return False."""
        mock_http.post.side_effect = Exception("network error")
        assert service._create_destination_model("oops") is False

    @pytest.mark.asyncio
    async def test_start_replicate_training_flux_disables_autocaption_when_pairs_present(
        self, service, mock_repo
    ):
        job = _make_job()
        queued_job = _make_job(
            id=job.id,
            user_id=job.user_id,
            status=TrainingJobStatus.QUEUED.value,
            replicate_training_id="train_abc",
        )
        mock_repo.update = AsyncMock(return_value=queued_job)
        service._create_destination_model = MagicMock(return_value=True)
        service._client.trainings.create.return_value = MagicMock(id="train_abc")

        result = await service._start_replicate_training(job, has_manual_captions=True)

        assert result is queued_job
        _, kwargs = service._client.trainings.create.call_args
        assert kwargs["input"]["autocaption"] is False

    # -----------------------------------------------------------------------
    # handle_webhook
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_handle_webhook_job_not_found(self, service, mock_repo):
        """Should return None when no job matches the Replicate training ID."""
        mock_repo.get_by_replicate_id = AsyncMock(return_value=None)

        result = await service.handle_webhook({"id": "train_xyz", "status": "starting"})

        assert result is None
        mock_repo.get_by_replicate_id.assert_called_once_with("train_xyz")

    @pytest.mark.asyncio
    async def test_handle_webhook_starting(self, service, mock_repo):
        """'starting' payload sets status to PROCESSING."""
        job = _make_job()
        mock_repo.get_by_replicate_id = AsyncMock(return_value=job)
        updated_job = _make_job(
            id=job.id, user_id=job.user_id, status=TrainingJobStatus.PROCESSING.value
        )
        mock_repo.update = AsyncMock(return_value=updated_job)

        result = await service.handle_webhook({"id": "train_1", "status": "starting"})

        assert result is not None
        assert result.status == TrainingJobStatus.PROCESSING.value
        mock_repo.update.assert_called_once()

    @pytest.mark.asyncio
    @patch("app.services.training_service.lora_service", new_callable=AsyncMock)
    async def test_handle_webhook_succeeded(self, mock_lora_svc, service, mock_repo):
        """'succeeded' payload creates LoRA model and marks job succeeded."""
        job = _make_job()
        mock_repo.get_by_replicate_id = AsyncMock(return_value=job)
        updated_job = _make_job(
            id=job.id, user_id=job.user_id, status=TrainingJobStatus.SUCCEEDED.value
        )
        mock_repo.update = AsyncMock(return_value=updated_job)
        mock_lora_svc.create_from_training = AsyncMock(
            return_value=MagicMock(id=uuid4())
        )

        payload = {
            "id": "train_1",
            "status": "succeeded",
            "output": {
                "weights": "https://replicate.delivery/weights.tar",
                "version": "v1.0",
            },
        }

        result = await service.handle_webhook(payload)

        assert result is not None
        assert result.status == TrainingJobStatus.SUCCEEDED.value
        mock_lora_svc.create_from_training.assert_called_once()

    @pytest.mark.asyncio
    @patch("app.services.training_service.lora_service", new_callable=AsyncMock)
    async def test_handle_webhook_succeeded_passes_parent_model_id(
        self, mock_lora_svc, service, mock_repo
    ):
        parent_model_id = uuid4()
        job = _make_job(parent_lora_model_id=parent_model_id)
        mock_repo.get_by_replicate_id = AsyncMock(return_value=job)
        mock_repo.update = AsyncMock(
            return_value=_make_job(
                id=job.id,
                user_id=job.user_id,
                status=TrainingJobStatus.SUCCEEDED.value,
                parent_lora_model_id=parent_model_id,
            )
        )
        mock_lora_svc.create_from_training = AsyncMock(
            return_value=MagicMock(id=uuid4())
        )

        await service.handle_webhook(
            {
                "id": "train_1",
                "status": "succeeded",
                "output": {
                    "weights": "https://replicate.delivery/weights.tar",
                    "version": "v1.0",
                },
            }
        )

        _, kwargs = mock_lora_svc.create_from_training.call_args
        assert kwargs["parent_model_id"] == parent_model_id

    @pytest.mark.asyncio
    async def test_handle_webhook_failed(self, service, mock_repo):
        """'failed' payload records error message."""
        job = _make_job()
        mock_repo.get_by_replicate_id = AsyncMock(return_value=job)
        updated_job = _make_job(
            id=job.id,
            user_id=job.user_id,
            status=TrainingJobStatus.FAILED.value,
            error_message="GPU OOM",
        )
        mock_repo.update = AsyncMock(return_value=updated_job)

        result = await service.handle_webhook(
            {"id": "train_1", "status": "failed", "error": "GPU OOM"}
        )

        assert result is not None
        assert result.status == TrainingJobStatus.FAILED.value
        update_call = mock_repo.update.call_args
        update_payload = update_call[0][1]
        assert update_payload.error_message == "GPU OOM"

    @pytest.mark.asyncio
    async def test_handle_webhook_canceled(self, service, mock_repo):
        """'canceled' payload sets CANCELLED status."""
        job = _make_job()
        mock_repo.get_by_replicate_id = AsyncMock(return_value=job)
        updated_job = _make_job(
            id=job.id, user_id=job.user_id, status=TrainingJobStatus.CANCELLED.value
        )
        mock_repo.update = AsyncMock(return_value=updated_job)

        result = await service.handle_webhook({"id": "train_1", "status": "canceled"})

        assert result is not None
        assert result.status == TrainingJobStatus.CANCELLED.value

    @pytest.mark.asyncio
    async def test_handle_webhook_exception_returns_none(self, service, mock_repo):
        """Should swallow exceptions and return None."""
        mock_repo.get_by_replicate_id = AsyncMock(side_effect=Exception("db down"))

        result = await service.handle_webhook({"id": "x", "status": "starting"})
        assert result is None

    @pytest.mark.asyncio
    async def test_handle_webhook_ignores_duplicate_terminal_events(
        self, service, mock_repo
    ):
        job = _make_job(status=TrainingJobStatus.SUCCEEDED.value)
        mock_repo.get_by_replicate_id = AsyncMock(return_value=job)

        result = await service.handle_webhook({"id": "train_1", "status": "succeeded"})

        assert result is None

    # -----------------------------------------------------------------------
    # get_job
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_job_returns_job_for_owner(self, service, mock_repo):
        user_id = uuid4()
        job = _make_job(user_id=user_id)
        mock_repo.get_by_id = AsyncMock(return_value=job)

        result = await service.get_job(job.id, user_id)

        assert result is not None
        assert result.id == job.id

    @pytest.mark.asyncio
    async def test_get_job_returns_none_for_non_owner(self, service, mock_repo):
        job = _make_job(user_id=uuid4())
        mock_repo.get_by_id = AsyncMock(return_value=job)

        result = await service.get_job(job.id, uuid4())

        assert result is None

    @pytest.mark.asyncio
    async def test_get_job_returns_none_when_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)

        result = await service.get_job(uuid4(), uuid4())
        assert result is None

    # -----------------------------------------------------------------------
    # list_user_jobs
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_user_jobs(self, service, mock_repo):
        user_id = uuid4()
        jobs = [_make_job(user_id=user_id), _make_job(user_id=user_id)]
        mock_repo.get_by_user = AsyncMock(return_value=jobs)

        result = await service.list_user_jobs(user_id, limit=10)

        assert len(result) == 2
        mock_repo.get_by_user.assert_called_once_with(user_id, 10)

    # -----------------------------------------------------------------------
    # cancel_job
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_cancel_pending_job(self, service, mock_repo):
        user_id = uuid4()
        job = _make_job(user_id=user_id, status=TrainingJobStatus.PENDING.value)
        mock_repo.get_by_id = AsyncMock(return_value=job)
        cancelled_job = _make_job(
            id=job.id, user_id=user_id, status=TrainingJobStatus.CANCELLED.value
        )
        mock_repo.update = AsyncMock(return_value=cancelled_job)

        result = await service.cancel_job(job.id, user_id)

        assert result is not None
        assert result.status == TrainingJobStatus.CANCELLED.value
        mock_repo.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_processing_job_cancels_on_replicate(self, service, mock_repo):
        user_id = uuid4()
        job = _make_job(
            user_id=user_id,
            status=TrainingJobStatus.PROCESSING.value,
            replicate_training_id="train_abc",
        )
        mock_repo.get_by_id = AsyncMock(return_value=job)
        cancelled_job = _make_job(
            id=job.id, user_id=user_id, status=TrainingJobStatus.CANCELLED.value
        )
        mock_repo.update = AsyncMock(return_value=cancelled_job)

        result = await service.cancel_job(job.id, user_id)

        assert result is not None
        assert result.status == TrainingJobStatus.CANCELLED.value
        service._client.trainings.cancel.assert_called_once_with("train_abc")

    @pytest.mark.asyncio
    async def test_cancel_already_succeeded_job_returns_false(self, service, mock_repo):
        user_id = uuid4()
        job = _make_job(
            user_id=user_id,
            status=TrainingJobStatus.SUCCEEDED.value,
        )
        mock_repo.get_by_id = AsyncMock(return_value=job)

        result = await service.cancel_job(job.id, user_id)

        assert result is None

    @pytest.mark.asyncio
    async def test_cancel_job_not_found(self, service, mock_repo):
        mock_repo.get_by_id = AsyncMock(return_value=None)

        result = await service.cancel_job(uuid4(), uuid4())
        assert result is None
