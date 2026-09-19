"""Tests for the Server-Sent Events stream at /api/v1/sse/events."""

import json
from uuid import uuid4
from unittest.mock import MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user_id
from app.main import app


class TestSSEEndpoints:
    """Tests for /api/v1/sse/* endpoints."""

    USER_ID = uuid4()

    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def override_auth(self):
        app.dependency_overrides[get_current_user_id] = lambda: self.USER_ID
        yield
        app.dependency_overrides.clear()

    # ------------------------------------------------------------------ #
    # GET /api/v1/sse/events - response structure
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_returns_event_stream_content_type(self, mock_broker, client):
        """The response must be text/event-stream."""

        async def _empty_gen(user_id):
            yield {"type": "training_update", "status": "done"}

        mock_broker.subscribe = MagicMock(return_value=_empty_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            assert resp.status_code == status.HTTP_200_OK
            assert "text/event-stream" in resp.headers["content-type"]

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_sets_cache_control_no_cache(self, mock_broker, client):
        async def _gen(user_id):
            yield {"type": "training_update", "status": "done"}

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            assert resp.headers.get("cache-control") == "no-cache"

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_sets_connection_keepalive(self, mock_broker, client):
        async def _gen(user_id):
            yield {"type": "training_update", "status": "done"}

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            assert resp.headers.get("connection") == "keep-alive"

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_sets_nginx_buffering_header(self, mock_broker, client):
        async def _gen(user_id):
            yield {"type": "training_update", "status": "done"}

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            assert resp.headers.get("x-accel-buffering") == "no"

    # ------------------------------------------------------------------ #
    # GET /api/v1/sse/events - event format
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_streams_event_with_correct_format(self, mock_broker, client):
        """Each event must follow SSE format: event: <type>\\ndata: <json>\\n\\n"""
        event_payload = {
            "type": "training_update",
            "job_id": str(uuid4()),
            "status": "processing",
            "model_name": "test-lora",
        }

        async def _gen(user_id):
            yield event_payload

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            raw = b""
            for chunk in resp.iter_bytes():
                raw += chunk
                break  # Read first event only

        text = raw.decode()
        assert text.startswith("event: training_update\n")
        assert "data: " in text

        # Extract and validate the JSON data line
        for line in text.strip().split("\n"):
            if line.startswith("data: "):
                data = json.loads(line[len("data: ") :])
                assert data["type"] == "training_update"
                assert data["status"] == "processing"
                break

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_streams_multiple_events(self, mock_broker, client):
        events = [
            {"type": "training_update", "status": "processing"},
            {"type": "training_update", "status": "succeeded"},
        ]

        async def _gen(user_id):
            for evt in events:
                yield evt

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        collected = []
        with client.stream("GET", "/api/v1/sse/events") as resp:
            raw = b""
            for chunk in resp.iter_bytes():
                raw += chunk

        text = raw.decode()
        for line in text.strip().split("\n"):
            if line.startswith("data: "):
                collected.append(json.loads(line[len("data: ") :]))

        assert len(collected) == 2
        assert collected[0]["status"] == "processing"
        assert collected[1]["status"] == "succeeded"

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_uses_event_type_from_payload(self, mock_broker, client):
        """The SSE 'event:' field should come from the event dict's 'type' key."""

        async def _gen(user_id):
            yield {"type": "custom_event_type", "data": "hello"}

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            raw = b""
            for chunk in resp.iter_bytes():
                raw += chunk
                break

        text = raw.decode()
        assert "event: custom_event_type\n" in text

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_defaults_event_type_to_message(self, mock_broker, client):
        """When event dict lacks 'type', default SSE event type should be 'message'."""

        async def _gen(user_id):
            yield {"data": "no-type-key"}

        mock_broker.subscribe = MagicMock(return_value=_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            raw = b""
            for chunk in resp.iter_bytes():
                raw += chunk
                break

        text = raw.decode()
        assert "event: message\n" in text

    # ------------------------------------------------------------------ #
    # Authentication required
    # ------------------------------------------------------------------ #

    def test_sse_events_requires_auth_in_production(self, client):
        """Without auth override and without an Authorization header, the
        endpoint must reject the request. The dev-mode auth bypass is now
        opt-in (settings.dev_auth_bypass_enabled) and defaults to False in
        every shipped config, so an unauthenticated request here should be
        rejected with 401, not silently mapped to a default user."""
        # Remove auth override for this test
        app.dependency_overrides.clear()
        with client.stream("GET", "/api/v1/sse/events") as resp:
            assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    # ------------------------------------------------------------------ #
    # Edge cases
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.sse.sse_broker")
    def test_sse_events_handles_empty_stream(self, mock_broker, client):
        """If the generator yields nothing and stops, the response should still be valid."""

        async def _empty_gen(user_id):
            return
            yield  # Make it an async generator

        mock_broker.subscribe = MagicMock(return_value=_empty_gen(self.USER_ID))

        with client.stream("GET", "/api/v1/sse/events") as resp:
            assert resp.status_code == status.HTTP_200_OK
            body = b""
            for chunk in resp.iter_bytes():
                body += chunk
            # Empty stream is fine
            assert body == b""

    def test_legacy_sse_training_route_is_gone(self, client):
        """The old /sse/training alias was removed; only /sse/events exists."""
        resp = client.get("/api/v1/sse/training")
        assert resp.status_code == status.HTTP_404_NOT_FOUND
