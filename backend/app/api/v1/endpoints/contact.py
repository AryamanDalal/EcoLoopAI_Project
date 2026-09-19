"""Public contact-form endpoint.

Unauthenticated by design (visitors use it before they have an account); input
lengths are bounded by the schema so it cannot be used to store arbitrary
payloads. Persistence and notification live in ``contact_service``.
"""

from logging import getLogger

from fastapi import APIRouter, HTTPException, status

from app.api.v1.schemas.contact_schemas import ContactRequest, ContactResponse
from app.services.contact_service import contact_service

logger = getLogger(__name__)
router = APIRouter(prefix="/contact", tags=["contact"])


@router.post("", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
async def submit_contact(request: ContactRequest) -> ContactResponse:
    try:
        stored = await contact_service.submit_message(
            name=request.name,
            email=request.email,
            subject=request.subject,
            message=request.message,
        )
        return ContactResponse(
            id=str(stored.id), created_at=stored.created_at.isoformat()
        )
    except Exception as exc:
        logger.error("Contact form submission failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit contact form",
        ) from exc
