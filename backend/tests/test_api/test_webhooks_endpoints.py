"""Tests for webhook endpoints (Replicate training callbacks)."""

import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.main import app
from app.api.v1.endpoints.webhooks import WEBHOOK_TIMESTAMP_TOLERANCE_SECONDS

# Synthetic signing secrets; they only need the Replicate "whsec_" prefix shape.
TEST_WEBHOOK_SECRET = "whsec_unit-test-secret"
WRONG_WEBHOOK_SECRET = "whsec_unit-test-wrong-secret"


def _make_job(**overrides):
    """Return a mock training job domain object for webhook results."""
    defaults = {
        "id": uuid4(),
        "user_id": uuid4(),
        "model_name": "Humpback LoRA",
        "trigger_word": "HMPBK",
        "model_type": "flux",
        "status": "succeeded",
        "progress": 1.0,
        "error_message": None,
        "output_lora_model_id": None,
        "created_at": datetime(2025, 6, 1),
        "started_at": datetime(2025, 6, 1),
        "completed_at": datetime(2025, 6, 1),
    }
    defaults.update(overrides)
    return MagicMock(**defaults)


def _signed_headers(payload: dict, secret: str, *, timestamp: int | None = None):
    body = json.dumps(payload).encode("utf-8")
    webhook_id = "msg_123"
    webhook_timestamp = timestamp or int(datetime.now(timezone.utc).timestamp())
    key = secret[6:] if secret.startswith("whsec_") else secret
    signed_content = f"{webhook_id}.{webhook_timestamp}.{body.decode('utf-8')}"
    signature = base64.b64encode(
        hmac.new(
            key.encode("utf-8"),
            signed_content.encode("utf-8"),
            hashlib.sha256,
        ).digest()
    ).decode("utf-8")
    return {
        "Content-Type": "application/json",
        "webhook-id": webhook_id,
        "webhook-timestamp": str(webhook_timestamp),
        "webhook-signature": f"v1,{signature}",
    }


class TestWebhooksEndpoints:
    """Tests for /api/v1/webhooks/* endpoints."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    # ------------------------------------------------------------------ #
    # POST /api/v1/webhooks/replicate/training
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_processes_training_completed(
        self, mock_training, mock_broker, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        job = _make_job(status="succeeded")
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {
            "id": "train-abc123",
            "status": "succeeded",
            "output": {"version": "owner/model:abc"},
        }
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json() == {"status": "ok"}

        mock_training.handle_webhook.assert_awaited_once_with(payload)
        mock_broker.publish.assert_awaited_once()

        # Verify the SSE event structure
        call_kwargs = mock_broker.publish.await_args.kwargs
        assert call_kwargs["user_id"] == job.user_id
        event = call_kwargs["event"]
        assert event["type"] == "training_update"
        assert event["job_id"] == str(job.id)
        assert event["status"] == "succeeded"
        assert event["model_name"] == "Humpback LoRA"
        assert event["output_model_id"] is None

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_processes_training_failed(
        self, mock_training, mock_broker, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        job = _make_job(status="failed", error_message="OOM")
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {"id": "train-fail", "status": "failed", "error": "OOM"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK
        mock_broker.publish.assert_awaited_once()

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_skips_sse_when_handle_returns_none(
        self, mock_training, mock_broker, mock_settings, client
    ):
        """If the training_service does not find/update a job, no SSE event fires."""
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        mock_training.handle_webhook = AsyncMock(return_value=None)
        mock_broker.publish = AsyncMock()

        payload = {"id": "train-unknown", "status": "processing"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json() == {"status": "ok"}
        mock_broker.publish.assert_not_awaited()

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_returns_500_on_handler_exception(
        self, mock_training, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        mock_training.handle_webhook = AsyncMock(
            side_effect=RuntimeError("db connection lost")
        )

        payload = {"id": "train-err", "status": "succeeded"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert resp.json()["detail"] == "Webhook processing failed"

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_accepts_processing_status(
        self, mock_training, mock_broker, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        job = _make_job(status="processing")
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {"id": "train-proc", "status": "processing"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK
        event = mock_broker.publish.await_args.kwargs["event"]
        assert event["status"] == "processing"

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_event_includes_timestamp(
        self, mock_training, mock_broker, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        job = _make_job()
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {"id": "train-ts", "status": "succeeded"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK
        event = mock_broker.publish.await_args.kwargs["event"]
        assert "timestamp" in event

    @patch("app.api.v1.endpoints.webhooks.settings")
    def test_webhook_rejects_empty_body(self, mock_settings, client):
        """Sending no JSON body should result in an error."""
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        resp = client.post(
            "/api/v1/webhooks/replicate/training",
            content=b"",
            headers={"Content-Type": "application/json"},
        )
        # The handler reads the raw body and json.loads it inside a broad
        # except, so a non-JSON body deterministically becomes a 500.
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_handles_extra_payload_fields_gracefully(
        self, mock_training, mock_broker, mock_settings, client
    ):
        """Replicate may add new fields over time; handler should not break."""
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        job = _make_job()
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {
            "id": "train-extra",
            "status": "succeeded",
            "metrics": {"training_loss": 0.012},
            "new_field": "unexpected",
        }
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_publishes_correct_user_id(
        self, mock_training, mock_broker, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "development"
        target_user = uuid4()
        job = _make_job(user_id=target_user)
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {"id": "train-user", "status": "succeeded"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_200_OK
        assert mock_broker.publish.await_args.kwargs["user_id"] == target_user

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.sse_broker")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_accepts_valid_signature(
        self, mock_training, mock_broker, mock_settings, client
    ):
        secret = TEST_WEBHOOK_SECRET
        mock_settings.replicate_webhook_secret = secret
        job = _make_job()
        mock_training.handle_webhook = AsyncMock(return_value=job)
        mock_broker.publish = AsyncMock()

        payload = {"id": "train-signed", "status": "succeeded"}
        resp = client.post(
            "/api/v1/webhooks/replicate/training",
            content=json.dumps(payload).encode("utf-8"),
            headers=_signed_headers(payload, secret),
        )

        assert resp.status_code == status.HTTP_200_OK

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_rejects_invalid_signature(
        self, mock_training, mock_settings, client
    ):
        secret = TEST_WEBHOOK_SECRET
        mock_settings.replicate_webhook_secret = secret
        mock_training.handle_webhook = AsyncMock()

        payload = {"id": "train-bad-sig", "status": "succeeded"}
        headers = _signed_headers(payload, WRONG_WEBHOOK_SECRET)
        resp = client.post(
            "/api/v1/webhooks/replicate/training",
            content=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        mock_training.handle_webhook.assert_not_awaited()

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_rejects_stale_timestamp(
        self, mock_training, mock_settings, client
    ):
        secret = TEST_WEBHOOK_SECRET
        mock_settings.replicate_webhook_secret = secret
        mock_training.handle_webhook = AsyncMock()

        payload = {"id": "train-old", "status": "succeeded"}
        headers = _signed_headers(
            payload,
            secret,
            timestamp=int(datetime.now(timezone.utc).timestamp())
            - (WEBHOOK_TIMESTAMP_TOLERANCE_SECONDS + 1),
        )
        resp = client.post(
            "/api/v1/webhooks/replicate/training",
            content=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    # ------------------------------------------------------------------ #
    # Missing secret: fail closed outside development
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_rejects_unsigned_payload_in_production(
        self, mock_training, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = None
        mock_settings.environment = "production"
        mock_training.handle_webhook = AsyncMock()

        payload = {"id": "train-unsigned", "status": "succeeded"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        mock_training.handle_webhook.assert_not_awaited()

    @patch("app.api.v1.endpoints.webhooks.settings")
    @patch("app.api.v1.endpoints.webhooks.training_service")
    def test_webhook_rejects_missing_signature_headers_when_secret_set(
        self, mock_training, mock_settings, client
    ):
        mock_settings.replicate_webhook_secret = TEST_WEBHOOK_SECRET
        mock_training.handle_webhook = AsyncMock()

        payload = {"id": "train-no-headers", "status": "succeeded"}
        resp = client.post("/api/v1/webhooks/replicate/training", json=payload)

        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        mock_training.handle_webhook.assert_not_awaited()
