"""Request/response schemas for the /auth endpoints."""

from uuid import UUID

from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class SessionResponse(BaseModel):
    user_id: UUID
    email: EmailStr
    role: str
    auth_source: str


class LoginResponse(SessionResponse):
    access_token: str
    token_type: str = "bearer"
