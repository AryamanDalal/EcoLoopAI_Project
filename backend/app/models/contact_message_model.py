"""Pydantic schemas for the `contact_messages` table (contact-form submissions)."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import EmailStr, Field

from app.models.custom_models import CustomModel, CustomModelInsert


class ContactMessage(CustomModel):
    id: UUID
    name: str
    email: EmailStr
    subject: str
    message: str
    created_at: datetime


class ContactMessageInsert(CustomModelInsert):
    name: str
    email: EmailStr
    subject: str
    message: str
    created_at: Optional[datetime] = Field(default=None)
