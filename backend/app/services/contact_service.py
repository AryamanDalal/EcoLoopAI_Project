"""Persists contact-form submissions.

Submitter name and email are personal data, so only the stored row id is logged.
"""

from logging import getLogger
from typing import Optional

from app.db.supabase.sb_contact_messages_repo import SupabaseContactMessagesRepository
from app.models.contact_message_model import ContactMessage, ContactMessageInsert

logger = getLogger(__name__)


class ContactService:
    """Stores messages from the public contact form."""

    def __init__(self, repository: Optional[SupabaseContactMessagesRepository] = None):
        self.repository = repository or SupabaseContactMessagesRepository()

    async def submit_message(
        self, name: str, email: str, subject: str, message: str
    ) -> ContactMessage:
        """Persist a contact form submission.

        Any failure here (DB outage, missing table, validation error) must be
        allowed to propagate to the caller rather than being swallowed into a
        fabricated "success" response. A real DB outage looks identical to a
        success from the caller's perspective if we fake it: the message is
        just silently lost. The API layer (app/api/v1/endpoints/contact.py)
        already turns any exception raised here into a proper 500 response.
        """
        payload = ContactMessageInsert(
            name=name, email=email, subject=subject, message=message
        )
        stored = await self.repository.insert(payload)

        if not stored:
            logger.error("Failed to store contact message (repository returned None)")
            raise RuntimeError("Failed to store contact message")

        logger.info("Stored contact message id=%s", stored.id)
        return stored


contact_service = ContactService()
