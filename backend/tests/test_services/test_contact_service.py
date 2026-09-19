"""
Tests for ContactService.
Covers submit_message happy path and failure propagation (no more silent
fake-success fallback — see app/services/contact_service.py).
"""

import pytest
from unittest.mock import AsyncMock
from uuid import uuid4
from datetime import datetime

from app.services.contact_service import ContactService
from app.models.contact_message_model import ContactMessage, ContactMessageInsert


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_contact_message(**overrides) -> ContactMessage:
    defaults = dict(
        id=uuid4(),
        name="Jane Doe",
        email="jane@example.com",
        subject="Inquiry",
        message="Hello, I have a question.",
        created_at=datetime(2025, 6, 1),
    )
    defaults.update(overrides)
    return ContactMessage.model_validate(defaults)


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestContactService:

    @pytest.fixture
    def mock_repo(self):
        return AsyncMock()

    @pytest.fixture
    def service(self, mock_repo):
        svc = ContactService(repository=mock_repo)
        return svc

    # -----------------------------------------------------------------------
    # submit_message – happy path
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_submit_message_success(self, service, mock_repo):
        """When repository insert succeeds, the stored record is returned."""
        stored = _make_contact_message()
        mock_repo.insert = AsyncMock(return_value=stored)

        result = await service.submit_message(
            name="Jane Doe",
            email="jane@example.com",
            subject="Inquiry",
            message="Hello, I have a question.",
        )

        assert result.id == stored.id
        assert result.name == "Jane Doe"
        assert result.email == "jane@example.com"
        mock_repo.insert.assert_called_once()

    @pytest.mark.asyncio
    async def test_submit_message_insert_payload_correct(self, service, mock_repo):
        """Verify the ContactMessageInsert payload matches input."""
        stored = _make_contact_message()
        mock_repo.insert = AsyncMock(return_value=stored)

        await service.submit_message(
            name="Alice",
            email="alice@example.com",
            subject="Subject",
            message="Body",
        )

        insert_arg = mock_repo.insert.call_args[0][0]
        assert isinstance(insert_arg, ContactMessageInsert)
        assert insert_arg.name == "Alice"
        assert insert_arg.email == "alice@example.com"
        assert insert_arg.subject == "Subject"
        assert insert_arg.message == "Body"

    # -----------------------------------------------------------------------
    # submit_message – repository returns None (insert failed)
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_submit_message_insert_returns_none_raises(self, service, mock_repo):
        """When repo.insert returns None, the failure must propagate as an
        error instead of being silently replaced with a fake success."""
        mock_repo.insert = AsyncMock(return_value=None)

        with pytest.raises(RuntimeError):
            await service.submit_message(
                name="Bob",
                email="bob@example.com",
                subject="Feedback",
                message="Great work!",
            )

    # -----------------------------------------------------------------------
    # submit_message – repository raises exception (e.g. DB outage)
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_submit_message_exception_propagates(self, service, mock_repo):
        """When the repository raises, the exception must propagate — a real
        DB outage must not look identical to a stored message."""
        mock_repo.insert = AsyncMock(side_effect=Exception("relation does not exist"))

        with pytest.raises(Exception, match="relation does not exist"):
            await service.submit_message(
                name="Charlie",
                email="charlie@example.com",
                subject="Help",
                message="Table is missing!",
            )

    # -----------------------------------------------------------------------
    # Default constructor
    # -----------------------------------------------------------------------

    def test_default_constructor_creates_repository(self):
        """ContactService() with no args should create a default repository."""
        svc = ContactService()
        assert svc.repository is not None
