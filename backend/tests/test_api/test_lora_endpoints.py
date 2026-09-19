"""Tests for LoRA model and training endpoints."""

from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_id
from app.main import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_model(**overrides):
    """Return a mock LoRA model domain object."""
    defaults = {
        "id": uuid4(),
        "name": "Humpback Flux LoRA",
        "description": "LoRA trained on humpback images",
        "trigger_word": "HMPBK",
        "source_type": "replicate_trained",
        "model_type": "flux",
        "weights_url": "https://storage.example.com/weights.safetensors",
        "external_url": None,
        "thumbnail_url": None,
        "version": 1,
        "parent_model_id": None,
        "is_owner": True,
        "user_id": None,
        "training_job_id": None,
        "created_at": datetime(2025, 6, 1),
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_job(**overrides):
    """Return a mock training job domain object."""
    defaults = {
        "id": uuid4(),
        "user_id": uuid4(),
        "model_name": "Humpback LoRA",
        "trigger_word": "HMPBK",
        "model_type": "flux",
        "status": "pending",
        "progress": None,
        "error_message": None,
        "estimated_cost": None,
        "actual_cost": None,
        "created_at": datetime(2025, 6, 1),
        "started_at": None,
        "completed_at": None,
        "replicate_training_id": None,
        "output_lora_model_id": None,
        "parent_lora_model_id": None,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestLoraEndpoints:
    """Tests for /api/v1/lora/* endpoints."""

    USER_ID = uuid4()

    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def override_auth(self):
        """Bypass auth by returning a fixed user id for all requests."""
        app.dependency_overrides[get_current_user_id] = lambda: self.USER_ID
        yield
        app.dependency_overrides.clear()

    # ------------------------------------------------------------------ #
    # GET /api/v1/lora/models
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_list_models_returns_model_list(self, mock_svc, client):
        model = _make_model(user_id=self.USER_ID)
        mock_svc.list_available_models = AsyncMock(return_value=[model])

        resp = client.get("/api/v1/lora/models")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 1
        assert len(data["models"]) == 1
        assert data["models"][0]["name"] == "Humpback Flux LoRA"

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_list_models_returns_empty_when_none_exist(self, mock_svc, client):
        mock_svc.list_available_models = AsyncMock(return_value=[])

        resp = client.get("/api/v1/lora/models")

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["total"] == 0
        assert resp.json()["models"] == []

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_list_models_returns_500_on_service_error(self, mock_svc, client):
        mock_svc.list_available_models = AsyncMock(side_effect=RuntimeError("db down"))

        resp = client.get("/api/v1/lora/models")

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert resp.json()["detail"] == "Failed to list models"

    # ------------------------------------------------------------------ #
    # GET /api/v1/lora/models/{model_id}
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_get_model_returns_model_details(self, mock_svc, client):
        model_id = uuid4()
        model = _make_model(id=model_id, user_id=self.USER_ID)
        mock_svc.get_model = AsyncMock(return_value=model)

        resp = client.get(f"/api/v1/lora/models/{model_id}")

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["id"] == str(model_id)

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_get_model_returns_404_when_missing(self, mock_svc, client):
        mock_svc.get_model = AsyncMock(return_value=None)

        resp = client.get(f"/api/v1/lora/models/{uuid4()}")

        assert resp.status_code == status.HTTP_404_NOT_FOUND
        assert resp.json()["detail"] == "Model not found or access denied"

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_get_model_returns_500_on_unexpected_error(self, mock_svc, client):
        mock_svc.get_model = AsyncMock(side_effect=RuntimeError("boom"))

        resp = client.get(f"/api/v1/lora/models/{uuid4()}")

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert resp.json()["detail"] == "Failed to get model"

    # ------------------------------------------------------------------ #
    # GET /api/v1/lora/models/{model_id}/training-images
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.training_service")
    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_get_training_images_returns_persisted_items(
        self, mock_lora_svc, mock_training_svc, client
    ):
        model_id = uuid4()
        training_job_id = uuid4()
        mock_lora_svc.get_model = AsyncMock(
            return_value=_make_model(
                id=model_id,
                user_id=self.USER_ID,
                training_job_id=training_job_id,
            )
        )
        mock_training_svc.list_training_images = AsyncMock(
            return_value=[
                {
                    "image_url": "https://storage.example.com/img0.jpg",
                    "caption": "HMPBK whale breaching",
                    "original_filename": "img0.jpg",
                }
            ]
        )

        resp = client.get(f"/api/v1/lora/models/{model_id}/training-images")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["original_filename"] == "img0.jpg"
        mock_training_svc.list_training_images.assert_awaited_once_with(training_job_id)

    # ------------------------------------------------------------------ #
    # POST /api/v1/lora/models/validate-hf
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_validate_hf_valid_repo(self, mock_svc, client):
        result = MagicMock(
            is_valid=True,
            model_type="flux",
            suggested_name="80s Cyberpunk",
            suggested_trigger_word="CYBRPNK",
            weights_file="lora.safetensors",
            error_message=None,
            repo_info={"id": "fofr/flux-80s-cyberpunk"},
        )
        mock_svc.validate_huggingface = AsyncMock(return_value=result)

        resp = client.post(
            "/api/v1/lora/models/validate-hf",
            json={"hf_repo_id": "fofr/flux-80s-cyberpunk"},
        )

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["is_valid"] is True
        assert data["model_type"] == "flux"

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_validate_hf_invalid_repo(self, mock_svc, client):
        result = MagicMock(
            is_valid=False,
            model_type=None,
            suggested_name=None,
            suggested_trigger_word=None,
            weights_file=None,
            error_message="No safetensors found",
            repo_info=None,
        )
        mock_svc.validate_huggingface = AsyncMock(return_value=result)

        resp = client.post(
            "/api/v1/lora/models/validate-hf",
            json={"hf_repo_id": "invalid/repo"},
        )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["is_valid"] is False

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_validate_hf_returns_error_on_exception(self, mock_svc, client):
        mock_svc.validate_huggingface = AsyncMock(
            side_effect=RuntimeError("HF API down")
        )

        resp = client.post(
            "/api/v1/lora/models/validate-hf",
            json={"hf_repo_id": "some/repo"},
        )

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["is_valid"] is False
        assert "Validation failed" in data["error_message"]
        assert "HF API down" not in data["error_message"]

    def test_validate_hf_rejects_short_repo_id(self, client):
        resp = client.post(
            "/api/v1/lora/models/validate-hf",
            json={"hf_repo_id": "ab"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    # ------------------------------------------------------------------ #
    # POST /api/v1/lora/models/import-hf
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_import_hf_success(self, mock_svc, client):
        model = _make_model(source_type="huggingface")
        mock_svc.import_huggingface_model = AsyncMock(return_value=model)

        resp = client.post(
            "/api/v1/lora/models/import-hf",
            json={
                "hf_repo_id": "fofr/flux-80s-cyberpunk",
                "model_name": "80s Cyberpunk",
                "model_type": "flux",
            },
        )

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["is_owner"] is True

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_import_hf_rejects_invalid_model_type(self, mock_svc, client):
        resp = client.post(
            "/api/v1/lora/models/import-hf",
            json={
                "hf_repo_id": "fofr/flux-80s-cyberpunk",
                "model_name": "Bad Type",
                "model_type": "dalle",
            },
        )

        # Rejected by the schema (Literal["flux", "sdxl"]) before the handler runs
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert any("model_type" in err["loc"] for err in resp.json()["detail"])

    @patch("app.api.v1.endpoints.lora.lora_service")
    def test_import_hf_returns_400_when_import_fails(self, mock_svc, client):
        mock_svc.import_huggingface_model = AsyncMock(return_value=None)

        resp = client.post(
            "/api/v1/lora/models/import-hf",
            json={
                "hf_repo_id": "fofr/flux-80s-cyberpunk",
                "model_name": "Import Fail",
                "model_type": "flux",
            },
        )

        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    # ------------------------------------------------------------------ #
    # POST /api/v1/lora/training/upload-images
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.supabase_storage")
    def test_upload_training_images_returns_items_with_manifest_captions(
        self, mock_storage, client
    ):
        mock_storage.upload_training_image = AsyncMock(
            side_effect=[f"https://storage.example.com/img{i}.jpg" for i in range(10)]
        )

        files = [
            ("files", (f"img{i}.jpg", b"image-bytes", "image/jpeg")) for i in range(10)
        ]
        manifest = "filename,caption\n" + "\n".join(
            f"img{i}.jpg,caption {i}" for i in range(10)
        )
        files.append(
            ("captions_file", ("captions.csv", manifest.encode("utf-8"), "text/csv"))
        )

        resp = client.post("/api/v1/lora/training/upload-images", files=files)

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["count"] == 10
        assert len(data["items"]) == 10
        assert data["items"][0]["caption"] == "caption 0"
        assert data["items"][0]["index"] == 0

    @patch("app.api.v1.endpoints.lora.supabase_storage")
    def test_upload_training_images_rejects_manifest_mismatch(
        self, mock_storage, client
    ):
        mock_storage.upload_training_image = AsyncMock()
        files = [
            ("files", (f"img{i}.jpg", b"image-bytes", "image/jpeg")) for i in range(10)
        ]
        manifest = "filename,caption\n" + "\n".join(
            f"img{i}.jpg,caption {i}" for i in range(9)
        )
        files.append(
            ("captions_file", ("captions.csv", manifest.encode("utf-8"), "text/csv"))
        )

        resp = client.post("/api/v1/lora/training/upload-images", files=files)

        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "Caption CSV is missing captions for" in resp.json()["detail"]

    @patch("app.api.v1.endpoints.lora.supabase_storage")
    def test_upload_training_images_supports_single_image(self, mock_storage, client):
        mock_storage.upload_training_image = AsyncMock(
            return_value="https://storage.example.com/img0.jpg"
        )

        resp = client.post(
            "/api/v1/lora/training/upload-images",
            files=[("files", ("img0.jpg", b"image-bytes", "image/jpeg"))],
        )

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["count"] == 1
        assert data["items"][0]["url"] == "https://storage.example.com/img0.jpg"

    # ------------------------------------------------------------------ #
    # POST /api/v1/lora/training/start
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.sse_broker")
    @patch("app.api.v1.endpoints.lora.training_service")
    def test_start_training_success(self, mock_svc, mock_broker, client):
        job = _make_job()
        mock_svc.create_training_job = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        training_pairs = [
            {
                "image_url": f"https://storage.example.com/img{i}.jpg",
                "caption": f"caption {i}",
            }
            for i in range(10)
        ]
        resp = client.post(
            "/api/v1/lora/training/start",
            json={
                "model_name": "Humpback LoRA",
                "trigger_word": "HMPBK",
                "model_type": "flux",
                "training_pairs": training_pairs,
            },
        )

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert "job" in data
        assert data["job"]["model_name"] == "Humpback LoRA"
        mock_broker.publish.assert_awaited_once()

    @patch("app.api.v1.endpoints.lora.sse_broker")
    @patch("app.api.v1.endpoints.lora.training_service")
    def test_start_training_passes_parent_model_id(self, mock_svc, mock_broker, client):
        parent_model_id = uuid4()
        job = _make_job(parent_lora_model_id=parent_model_id)
        mock_svc.create_training_job = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        training_pairs = [
            {
                "image_url": f"https://storage.example.com/img{i}.jpg",
                "caption": f"caption {i}",
            }
            for i in range(10)
        ]
        resp = client.post(
            "/api/v1/lora/training/start",
            json={
                "model_name": "Retrained LoRA",
                "trigger_word": "HMPBK",
                "model_type": "flux",
                "training_pairs": training_pairs,
                "parent_lora_model_id": str(parent_model_id),
            },
        )

        assert resp.status_code == status.HTTP_200_OK
        assert (
            mock_svc.create_training_job.await_args.kwargs["parent_lora_model_id"]
            == parent_model_id
        )
        assert resp.json()["job"]["parent_lora_model_id"] == str(parent_model_id)

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_start_training_rejects_invalid_model_type(self, mock_svc, client):
        training_pairs = [
            {
                "image_url": f"https://storage.example.com/img{i}.jpg",
                "caption": f"caption {i}",
            }
            for i in range(10)
        ]
        resp = client.post(
            "/api/v1/lora/training/start",
            json={
                "model_name": "Bad",
                "trigger_word": "BAD",
                "model_type": "dalle",
                "training_pairs": training_pairs,
            },
        )
        # Rejected by the schema (Literal["flux", "sdxl"]) before the handler runs
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert any("model_type" in err["loc"] for err in resp.json()["detail"])

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_start_training_rejects_too_few_pairs(self, mock_svc, client):
        training_pairs = [
            {
                "image_url": f"https://storage.example.com/img{i}.jpg",
                "caption": f"caption {i}",
            }
            for i in range(5)
        ]
        resp = client.post(
            "/api/v1/lora/training/start",
            json={
                "model_name": "Few",
                "trigger_word": "FEW",
                "model_type": "flux",
                "training_pairs": training_pairs,
            },
        )
        # Schema validation rejects < 10
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    @patch("app.api.v1.endpoints.lora.sse_broker")
    @patch("app.api.v1.endpoints.lora.training_service")
    def test_start_training_supports_legacy_image_urls(
        self, mock_svc, mock_broker, client
    ):
        job = _make_job()
        mock_svc.create_training_job = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        image_urls = [f"https://storage.example.com/img{i}.jpg" for i in range(10)]
        resp = client.post(
            "/api/v1/lora/training/start",
            json={
                "model_name": "Legacy",
                "trigger_word": "OLD",
                "model_type": "flux",
                "image_urls": image_urls,
            },
        )

        assert resp.status_code == status.HTTP_200_OK
        mock_svc.create_training_job.assert_awaited_once()

    # ------------------------------------------------------------------ #
    # GET /api/v1/lora/training/{job_id}
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_get_training_status_returns_job(self, mock_svc, client):
        job_id = uuid4()
        job = _make_job(id=job_id, status="processing", progress=0.5)
        mock_svc.get_job = AsyncMock(return_value=job)

        resp = client.get(f"/api/v1/lora/training/{job_id}")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == "processing"
        assert data["progress"] == 0.5

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_get_training_status_returns_404_when_missing(self, mock_svc, client):
        mock_svc.get_job = AsyncMock(return_value=None)

        resp = client.get(f"/api/v1/lora/training/{uuid4()}")

        assert resp.status_code == status.HTTP_404_NOT_FOUND

    # ------------------------------------------------------------------ #
    # GET /api/v1/lora/training
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_list_training_jobs_returns_jobs(self, mock_svc, client):
        jobs = [_make_job(), _make_job(status="succeeded")]
        mock_svc.list_user_jobs = AsyncMock(return_value=jobs)

        resp = client.get("/api/v1/lora/training")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 2
        assert len(data["jobs"]) == 2

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_list_training_jobs_returns_empty(self, mock_svc, client):
        mock_svc.list_user_jobs = AsyncMock(return_value=[])

        resp = client.get("/api/v1/lora/training")

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["total"] == 0

    # ------------------------------------------------------------------ #
    # POST /api/v1/lora/training/{job_id}/cancel
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.lora.sse_broker")
    @patch("app.api.v1.endpoints.lora.training_service")
    def test_cancel_training_success(self, mock_svc, mock_broker, client):
        mock_svc.cancel_job = AsyncMock(return_value=_make_job(status="cancelled"))
        mock_broker.publish = AsyncMock()

        resp = client.post(f"/api/v1/lora/training/{uuid4()}/cancel")

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["message"] == "Training job cancelled"
        mock_broker.publish.assert_awaited_once()

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_cancel_training_returns_400_when_not_cancellable(self, mock_svc, client):
        mock_svc.cancel_job = AsyncMock(return_value=False)

        resp = client.post(f"/api/v1/lora/training/{uuid4()}/cancel")

        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.json()["detail"] == "Could not cancel training job"

    @patch("app.api.v1.endpoints.lora.training_service")
    def test_cancel_training_returns_500_on_service_error(self, mock_svc, client):
        mock_svc.cancel_job = AsyncMock(side_effect=RuntimeError("oops"))

        resp = client.post(f"/api/v1/lora/training/{uuid4()}/cancel")

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
