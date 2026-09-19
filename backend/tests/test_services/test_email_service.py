"""
Tests for email_service module.
Covers ConsoleEmailService, ResendEmailService, and get_email_service factory.
"""

import logging
from unittest.mock import MagicMock, patch

import pytest

from app.services.email_service import (
    RESEND_API_URL,
    ConsoleEmailService,
    EmailService,
    ResendEmailService,
    get_email_service,
)


def _settings_mock(**overrides) -> MagicMock:
    """A settings stand-in with every attribute the module reads pinned.

    Patching ``settings`` wholesale means unpinned attributes become truthy
    MagicMock children, so each one used by email_service is set explicitly.
    """
    mock = MagicMock()
    mock.environment = "development"
    mock.frontend_url = "http://localhost:3000"
    mock.project_name = "ecoLoop"
    mock.email_verification_expire_hours = 48
    mock.email_from = "EcoLoop <onboarding@resend.dev>"
    mock.smtp_host = "smtp.gmail.com"
    mock.smtp_port = 465
    mock.smtp_email = None
    mock.smtp_password = None
    mock.resend_api_key = None
    for key, value in overrides.items():
        setattr(mock, key, value)
    return mock


# ---------------------------------------------------------------------------
# ConsoleEmailService
# ---------------------------------------------------------------------------


class TestConsoleEmailService:

    @pytest.fixture
    def service(self):
        return ConsoleEmailService()

    @pytest.mark.asyncio
    async def test_send_verification_email_logs(self, service, caplog):
        """In development the full verification link is logged."""
        with caplog.at_level(logging.INFO, logger="app.services.email_service"):
            await service.send_verification_email("user@example.com", "abc123")

        assert "user@example.com" in caplog.text
        assert "abc123" in caplog.text
        assert "verify-email" in caplog.text

    @pytest.mark.asyncio
    async def test_send_verification_email_does_not_raise(self, service):
        await service.send_verification_email("user@example.com", "token123")

    @pytest.mark.asyncio
    async def test_send_approval_notification_logs(self, service, caplog):
        """send_approval_notification should log the login URL."""
        with caplog.at_level(logging.INFO, logger="app.services.email_service"):
            await service.send_approval_notification("approved@example.com")

        assert "approved@example.com" in caplog.text
        assert "login" in caplog.text.lower()

    @pytest.mark.asyncio
    async def test_send_approval_notification_does_not_raise(self, service):
        await service.send_approval_notification("user@example.com")

    @pytest.mark.asyncio
    async def test_send_invite_email_logs_accept_invite_link(self, service, caplog):
        """Invite links point at the accept-invite page, not verify-email."""
        with caplog.at_level(logging.INFO, logger="app.services.email_service"):
            await service.send_invite_email("invite@example.com", "inv_token")

        assert "invite@example.com" in caplog.text
        assert "/accept-invite?token=inv_token" in caplog.text
        assert "verify-email" not in caplog.text

    @pytest.mark.asyncio
    async def test_send_invite_email_does_not_raise(self, service):
        await service.send_invite_email("invite@example.com", "token")

    @pytest.mark.asyncio
    @patch("app.services.email_service.settings")
    async def test_verification_url_uses_frontend_url(
        self, mock_settings, service, caplog
    ):
        """The verification link should contain the frontend_url from settings."""
        mock_settings.environment = "development"
        mock_settings.frontend_url = "https://my-app.example.com"

        with caplog.at_level(logging.INFO, logger="app.services.email_service"):
            await service.send_verification_email("user@example.com", "tok")

        assert "https://my-app.example.com/verify-email?token=tok" in caplog.text

    @pytest.mark.asyncio
    @patch("app.services.email_service.settings")
    async def test_redacts_token_outside_development(
        self, mock_settings, service, caplog
    ):
        """Outside development the token is redacted and a WARNING explains why."""
        mock_settings.environment = "production"
        mock_settings.frontend_url = "https://my-app.example.com"

        with caplog.at_level(logging.INFO, logger="app.services.email_service"):
            await service.send_verification_email("user@example.com", "secret-token")
            await service.send_invite_email("invite@example.com", "invite-secret")

        assert "secret-token" not in caplog.text
        assert "invite-secret" not in caplog.text
        assert "token=***" in caplog.text
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 2
        assert "No email backend configured" in warnings[0].getMessage()


# ---------------------------------------------------------------------------
# ResendEmailService
# ---------------------------------------------------------------------------


class TestResendEmailService:

    @pytest.fixture
    def service(self):
        return ResendEmailService(api_key="re_test_key")

    @pytest.fixture
    def mock_post(self):
        with patch("app.services.email_service.requests.post") as post:
            post.return_value = MagicMock(status_code=200)
            yield post

    @pytest.fixture(autouse=True)
    def settings_patch(self):
        with patch(
            "app.services.email_service.settings",
            _settings_mock(frontend_url="https://app.example.com"),
        ) as mock:
            yield mock

    @pytest.mark.asyncio
    async def test_send_verification_email_posts_to_resend(self, service, mock_post):
        await service.send_verification_email("user@example.com", "tok123")

        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert args[0] == RESEND_API_URL
        assert kwargs["headers"] == {"Authorization": "Bearer re_test_key"}
        assert kwargs["timeout"] == 15
        payload = kwargs["json"]
        assert payload["from"] == "EcoLoop <onboarding@resend.dev>"
        assert payload["to"] == ["user@example.com"]
        assert "Verify" in payload["subject"]
        assert "https://app.example.com/verify-email?token=tok123" in payload["html"]
        mock_post.return_value.raise_for_status.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_invite_email_uses_accept_invite_link(self, service, mock_post):
        await service.send_invite_email("new@example.com", "inv")

        payload = mock_post.call_args.kwargs["json"]
        assert payload["to"] == ["new@example.com"]
        assert "https://app.example.com/accept-invite?token=inv" in payload["html"]

    @pytest.mark.asyncio
    async def test_send_approval_notification_links_to_login(self, service, mock_post):
        await service.send_approval_notification("ok@example.com")

        payload = mock_post.call_args.kwargs["json"]
        assert "https://app.example.com/login" in payload["html"]
        assert "approved" in payload["subject"].lower()

    @pytest.mark.asyncio
    async def test_http_error_propagates(self, service, mock_post):
        """A non-2xx from Resend must surface, not be swallowed."""
        mock_post.return_value.raise_for_status.side_effect = RuntimeError("401")

        with pytest.raises(RuntimeError, match="401"):
            await service.send_verification_email("user@example.com", "tok")

    def test_api_key_falls_back_to_settings(self, settings_patch):
        settings_patch.resend_api_key = "re_from_settings"
        assert ResendEmailService().api_key == "re_from_settings"


# ---------------------------------------------------------------------------
# get_email_service factory
# ---------------------------------------------------------------------------


class TestGetEmailService:

    @patch("app.services.email_service.settings", _settings_mock(resend_api_key="re_1"))
    def test_returns_resend_when_api_key_set(self):
        svc = get_email_service()

        assert isinstance(svc, ResendEmailService)
        assert svc.api_key == "re_1"

    @patch("app.services.email_service.settings", _settings_mock())
    def test_returns_console_when_no_api_key(self):
        assert isinstance(get_email_service(), ConsoleEmailService)

    @patch("app.services.email_service.settings", _settings_mock(resend_api_key=""))
    def test_returns_console_when_api_key_empty(self):
        """Empty string is falsy, so ConsoleEmailService should be used."""
        assert isinstance(get_email_service(), ConsoleEmailService)

    @patch(
        "app.services.email_service.settings",
        _settings_mock(smtp_email="me@gmail.com", smtp_password="app-pw"),
    )
    def test_smtp_takes_precedence(self):
        from app.services.email_service import SmtpEmailService

        svc = get_email_service()
        assert isinstance(svc, SmtpEmailService)
        assert svc.sender_email == "me@gmail.com"

    def test_email_service_is_abstract(self):
        with pytest.raises(TypeError):
            EmailService()

    def test_console_email_service_is_email_service(self):
        assert issubclass(ConsoleEmailService, EmailService)

    def test_resend_email_service_is_email_service(self):
        assert issubclass(ResendEmailService, EmailService)
