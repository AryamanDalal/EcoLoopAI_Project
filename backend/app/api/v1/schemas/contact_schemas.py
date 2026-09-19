"""Request/response schemas for the public contact form."""

from typing import Annotated

from pydantic import BaseModel, EmailStr, StringConstraints

_Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
_Subject = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
_Message = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]


class ContactRequest(BaseModel):
    name: _Name
    email: EmailStr
    subject: _Subject
    message: _Message


class ContactResponse(BaseModel):
    id: str
    created_at: str
