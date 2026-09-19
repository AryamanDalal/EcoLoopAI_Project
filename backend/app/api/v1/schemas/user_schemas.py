"""Request/response schemas for the /users and /admin endpoints."""

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


# ============================================================================
# Request Schemas
# ============================================================================


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str
    display_name: Optional[str] = Field(None, max_length=100)


class VerifyEmailRequest(BaseModel):
    token: str


class AcceptInviteRequest(BaseModel):
    """Payload for completing an admin invitation by choosing a password."""

    token: str
    password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    display_name: Optional[str] = Field(None, max_length=100)
    username: Optional[str] = Field(None, max_length=100)
    organization: Optional[str] = Field(None, max_length=200)
    bio: Optional[str] = None


class AdminApproveRequest(BaseModel):
    user_id: UUID


class AdminInviteRequest(BaseModel):
    email: EmailStr
    role: Literal["user", "admin"] = "user"


# ============================================================================
# Response Schemas
# ============================================================================


class UserResponse(BaseModel):
    id: UUID
    email: str
    display_name: Optional[str] = None
    username: Optional[str] = None
    organization: Optional[str] = None
    bio: Optional[str] = None
    role: str
    email_status: str
    admin_approval: str
    created_at: datetime

    model_config = {"from_attributes": True}


class UserListResponse(BaseModel):
    users: list[UserResponse]
    total: int


class MessageResponse(BaseModel):
    message: str
