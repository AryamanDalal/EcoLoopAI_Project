"""Supabase repository for the contact_messages table (insert-only, no ABC)."""

from logging import getLogger
from typing import Optional

from pydantic import ValidationError

from app.db.session import supabase
from app.models.contact_message_model import ContactMessage, ContactMessageInsert

logger = getLogger(__name__)


class SupabaseContactMessagesRepository:
    def __init__(self, client=supabase):
        self.client = client
        self.table_name = "contact_messages"

    async def insert(self, payload: ContactMessageInsert) -> Optional[ContactMessage]:
        response = (
            self.client.table(self.table_name)
            .insert(payload.model_dump(exclude_none=True, mode="json"))
            .execute()
        )

        if not response.data:
            logger.error("Failed to insert contact message: empty response")
            return None

        try:
            return ContactMessage.model_validate(response.data[0])
        except ValidationError as exc:
            logger.error("Contact message validation failed: %s", exc)
            return None
