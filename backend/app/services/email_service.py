"""Transactional email delivery for account verification, approval and invites.

Three interchangeable backends implement :class:`EmailService`. ``get_email_service``
picks one from settings: SMTP when ``smtp_email``/``smtp_password`` are set, Resend
when ``resend_api_key`` is set, otherwise the console backend. The console backend
is a development convenience only: outside ``environment == "development"`` it
redacts tokens, because a deployment without a mail backend would otherwise lock
every self-registered user out (login requires a verified email) while the only
copy of their verification link sat in the server log.

The HTML templates live at module level so SMTP and Resend send identical mail.
"""

import asyncio
import smtplib
from abc import ABC, abstractmethod
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from logging import getLogger
from typing import Optional

import requests

from app.core.settings import settings

logger = getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"
RESEND_TIMEOUT_SECONDS = 15

_BUTTON_STYLE = (
    "display: inline-block; padding: 12px 24px; background: #1a73e8; "
    "color: white; text-decoration: none; border-radius: 6px; font-weight: bold;"
)


def _verification_url(token: str) -> str:
    return f"{settings.frontend_url}/verify-email?token={token}"


def _invite_url(token: str) -> str:
    return f"{settings.frontend_url}/accept-invite?token={token}"


def _login_url() -> str:
    return f"{settings.frontend_url}/login"


def _verification_html(url: str) -> str:
    return f"""
    <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
        <h2 style="color: #1a73e8;">Verify your {settings.project_name} account</h2>
        <p>Click the button below to verify your email address:</p>
        <a href="{url}" style="{_BUTTON_STYLE}">Verify Email</a>
        <p style="margin-top: 24px; color: #666; font-size: 13px;">
            If the button doesn't work, copy and paste this link:<br>
            <a href="{url}">{url}</a>
        </p>
        <p style="color: #999; font-size: 12px;">
            This link expires in {settings.email_verification_expire_hours} hours.
        </p>
    </div>
    """


def _approval_html(login_url: str) -> str:
    return f"""
    <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
        <h2 style="color: #1a73e8;">
            Your {settings.project_name} account has been approved!
        </h2>
        <p>An admin has approved your account. You can now log in:</p>
        <a href="{login_url}" style="{_BUTTON_STYLE}">Log In</a>
    </div>
    """


def _invite_html(url: str) -> str:
    return f"""
    <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
        <h2 style="color: #1a73e8;">You've been invited to {settings.project_name}</h2>
        <p>
            An admin has invited you to join {settings.project_name}.
            Click below to choose a password and activate your account:
        </p>
        <a href="{url}" style="{_BUTTON_STYLE}">Accept Invite</a>
        <p style="margin-top: 24px; color: #666; font-size: 13px;">
            If the button doesn't work, copy and paste this link:<br>
            <a href="{url}">{url}</a>
        </p>
    </div>
    """


class EmailService(ABC):
    """Interface every email backend implements."""

    @abstractmethod
    async def send_verification_email(self, email: str, token: str) -> None: ...

    @abstractmethod
    async def send_approval_notification(self, email: str) -> None: ...

    @abstractmethod
    async def send_invite_email(self, email: str, token: str) -> None: ...


class ConsoleEmailService(EmailService):
    """Logs instead of sending. The fallback when no mail backend is configured.

    In development the full link is logged at INFO so the developer can click
    it. Anywhere else the token is redacted and a WARNING explains that no email
    backend is configured, so the missing configuration is visible in the logs
    without leaking single-use credentials into them.
    """

    @staticmethod
    def _log_link(kind: str, email: str, url_with_token: str, redacted: str) -> None:
        if settings.environment == "development":
            logger.info("[EMAIL] %s email to %s", kind, email)
            logger.info("[EMAIL] %s link: %s", kind, url_with_token)
            return
        logger.warning(
            "[EMAIL] No email backend configured (set SMTP_EMAIL/SMTP_PASSWORD or "
            "RESEND_API_KEY); %s email to %s was NOT sent. Link (token redacted): %s",
            kind,
            email,
            redacted,
        )

    async def send_verification_email(self, email: str, token: str) -> None:
        self._log_link(
            "Verification", email, _verification_url(token), _verification_url("***")
        )

    async def send_approval_notification(self, email: str) -> None:
        logger.info("[EMAIL] Account approved notification to %s", email)
        logger.info("[EMAIL] Login at: %s", _login_url())

    async def send_invite_email(self, email: str, token: str) -> None:
        self._log_link("Invite", email, _invite_url(token), _invite_url("***"))


class SmtpEmailService(EmailService):
    """Sends via an SMTP server over implicit TLS (``smtp_host``/``smtp_port``).

    Defaults target Gmail with an App Password, but any SMTP_SSL relay works.
    """

    def __init__(self, sender_email: str, app_password: str):
        self.sender_email = sender_email
        self.app_password = app_password

    def _send(self, to_email: str, subject: str, html_body: str) -> None:
        """Blocking SMTP send; call through :meth:`_send_async`."""
        msg = MIMEMultipart("alternative")
        msg["From"] = f"{settings.project_name} <{self.sender_email}>"
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port) as server:
            server.login(self.sender_email, self.app_password)
            server.sendmail(self.sender_email, to_email, msg.as_string())

    async def _send_async(self, to_email: str, subject: str, html_body: str) -> None:
        await asyncio.to_thread(self._send, to_email, subject, html_body)

    async def send_verification_email(self, email: str, token: str) -> None:
        html = _verification_html(_verification_url(token))
        try:
            await self._send_async(
                email, f"Verify your {settings.project_name} account", html
            )
            logger.info("[SMTP] Verification email sent to %s", email)
        except Exception:
            logger.error(
                "[SMTP] Failed to send verification email to %s", email, exc_info=True
            )
            raise

    async def send_approval_notification(self, email: str) -> None:
        html = _approval_html(_login_url())
        try:
            await self._send_async(
                email, f"{settings.project_name} account approved", html
            )
            logger.info("[SMTP] Approval notification sent to %s", email)
        except Exception:
            logger.error(
                "[SMTP] Failed to send approval notification to %s",
                email,
                exc_info=True,
            )
            raise

    async def send_invite_email(self, email: str, token: str) -> None:
        html = _invite_html(_invite_url(token))
        try:
            await self._send_async(
                email, f"You've been invited to {settings.project_name}", html
            )
            logger.info("[SMTP] Invite email sent to %s", email)
        except Exception:
            logger.error(
                "[SMTP] Failed to send invite email to %s", email, exc_info=True
            )
            raise


class ResendEmailService(EmailService):
    """Sends through the Resend HTTP API (https://resend.com/docs/api-reference).

    The sender address is ``settings.email_from``; Resend's shared
    ``onboarding@resend.dev`` default only delivers to the account owner, so a
    verified domain must be configured for real users.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.resend_api_key

    def _post(self, to_email: str, subject: str, html_body: str) -> None:
        """Blocking HTTP call; call through :meth:`_send`."""
        response = requests.post(
            RESEND_API_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "from": settings.email_from,
                "to": [to_email],
                "subject": subject,
                "html": html_body,
            },
            timeout=RESEND_TIMEOUT_SECONDS,
        )
        response.raise_for_status()

    async def _send(self, to_email: str, subject: str, html_body: str) -> None:
        try:
            await asyncio.to_thread(self._post, to_email, subject, html_body)
            logger.info("[RESEND] Sent '%s' to %s", subject, to_email)
        except Exception:
            logger.error(
                "[RESEND] Failed to send '%s' to %s", subject, to_email, exc_info=True
            )
            raise

    async def send_verification_email(self, email: str, token: str) -> None:
        await self._send(
            email,
            f"Verify your {settings.project_name} account",
            _verification_html(_verification_url(token)),
        )

    async def send_approval_notification(self, email: str) -> None:
        await self._send(
            email,
            f"{settings.project_name} account approved",
            _approval_html(_login_url()),
        )

    async def send_invite_email(self, email: str, token: str) -> None:
        await self._send(
            email,
            f"You've been invited to {settings.project_name}",
            _invite_html(_invite_url(token)),
        )


def get_email_service() -> EmailService:
    """Select the email backend from settings (SMTP, then Resend, then console)."""
    if settings.smtp_email and settings.smtp_password:
        return SmtpEmailService(settings.smtp_email, settings.smtp_password)
    if settings.resend_api_key:
        return ResendEmailService(settings.resend_api_key)
    return ConsoleEmailService()
