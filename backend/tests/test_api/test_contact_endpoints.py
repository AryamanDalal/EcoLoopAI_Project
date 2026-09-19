"""Tests for contact form endpoint."""

from datetime import datetime
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.main import app


def _make_contact_message(**overrides):
    """Return a mock stored ContactMessage."""
    defaults = {
        "id": uuid4(),
        "name": "Jane Cetacean",
        "email": "jane@example.com",
        "subject": "Partnership Inquiry",
        "message": "I would like to collaborate on whale conservation.",
        "created_at": datetime(2025, 7, 1, 12, 0, 0),
    }
    defaults.update(overrides)
    return MagicMock(**defaults)


class TestContactEndpoints:
    """Tests for /api/v1/contact endpoint."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    # ------------------------------------------------------------------ #
    # POST /api/v1/contact
    # ------------------------------------------------------------------ #

    @patch("app.api.v1.endpoints.contact.contact_service")
    def test_submit_contact_success(self, mock_svc, client):
        stored = _make_contact_message()
        mock_svc.submit_message = AsyncMock(return_value=stored)

        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Jane Cetacean",
                "email": "jane@example.com",
                "subject": "Partnership Inquiry",
                "message": "I would like to collaborate on whale conservation.",
            },
        )

        assert resp.status_code == status.HTTP_201_CREATED
        data = resp.json()
        assert data["id"] == str(stored.id)
        assert "created_at" in data

    @patch("app.api.v1.endpoints.contact.contact_service")
    def test_submit_contact_passes_fields_to_service(self, mock_svc, client):
        stored = _make_contact_message()
        mock_svc.submit_message = AsyncMock(return_value=stored)

        client.post(
            "/api/v1/contact",
            json={
                "name": "Test User",
                "email": "user@test.com",
                "subject": "Subject Line",
                "message": "The message body.",
            },
        )

        mock_svc.submit_message.assert_awaited_once_with(
            name="Test User",
            email="user@test.com",
            subject="Subject Line",
            message="The message body.",
        )

    @patch("app.api.v1.endpoints.contact.contact_service")
    def test_submit_contact_returns_500_on_service_error(self, mock_svc, client):
        mock_svc.submit_message = AsyncMock(
            side_effect=RuntimeError("database unreachable")
        )

        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Crash Test",
                "email": "crash@test.com",
                "subject": "Error",
                "message": "Should fail.",
            },
        )

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert resp.json()["detail"] == "Failed to submit contact form"

    # ------------------------------------------------------------------ #
    # Validation: missing fields
    # ------------------------------------------------------------------ #

    def test_submit_contact_rejects_missing_name(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "email": "no-name@test.com",
                "subject": "Missing Name",
                "message": "Name is required.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_missing_email(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "No Email",
                "subject": "Missing Email",
                "message": "Email is required.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_missing_subject(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Test",
                "email": "test@test.com",
                "message": "Subject is required.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_missing_message(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Test",
                "email": "test@test.com",
                "subject": "Missing",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    # ------------------------------------------------------------------ #
    # Validation: invalid data
    # ------------------------------------------------------------------ #

    def test_submit_contact_rejects_invalid_email(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Test",
                "email": "not-an-email",
                "subject": "Invalid",
                "message": "Bad email format.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_empty_name(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "",
                "email": "test@test.com",
                "subject": "Empty Name",
                "message": "Name cannot be empty.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_whitespace_only_name(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "   ",
                "email": "test@test.com",
                "subject": "Whitespace",
                "message": "Name is whitespace only.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_message_over_5000_chars(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Long Message",
                "email": "long@test.com",
                "subject": "Over limit",
                "message": "x" * 5001,
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_name_over_100_chars(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "n" * 101,
                "email": "long-name@test.com",
                "subject": "Name too long",
                "message": "Body.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    def test_submit_contact_rejects_subject_over_200_chars(self, client):
        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Long Subject",
                "email": "long-subject@test.com",
                "subject": "s" * 201,
                "message": "Body.",
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    @patch("app.api.v1.endpoints.contact.contact_service")
    def test_submit_contact_accepts_message_at_5000_chars(self, mock_svc, client):
        stored = _make_contact_message(message="x" * 5000)
        mock_svc.submit_message = AsyncMock(return_value=stored)

        resp = client.post(
            "/api/v1/contact",
            json={
                "name": "Max Message",
                "email": "max@test.com",
                "subject": "At limit",
                "message": "x" * 5000,
            },
        )
        assert resp.status_code == status.HTTP_201_CREATED

    def test_submit_contact_rejects_empty_body(self, client):
        resp = client.post("/api/v1/contact", json={})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    @patch("app.api.v1.endpoints.contact.contact_service")
    def test_submit_contact_strips_whitespace_from_name(self, mock_svc, client):
        stored = _make_contact_message(name="Trimmed")
        mock_svc.submit_message = AsyncMock(return_value=stored)

        client.post(
            "/api/v1/contact",
            json={
                "name": "  Trimmed  ",
                "email": "trim@test.com",
                "subject": "Trim",
                "message": "Test whitespace strip.",
            },
        )

        call_kwargs = mock_svc.submit_message.await_args.kwargs
        assert call_kwargs["name"] == "Trimmed"
