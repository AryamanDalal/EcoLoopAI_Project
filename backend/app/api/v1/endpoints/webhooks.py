"""Inbound webhooks from external services (currently Replicate training).

Replicate signs webhooks Standard-Webhooks style: an HMAC-SHA256 over
``"{webhook-id}.{webhook-timestamp}.{body}"`` keyed with the signing secret
(minus its ``whsec_`` prefix). Verification fails closed outside development:
an unset ``REPLICATE_WEBHOOK_SECRET`` rejects every payload, because an
unauthenticated webhook would let anyone mark training jobs finished and
inject arbitrary model versions.
"""

import base64
import hashlib
import hmac
import json
import time
from logging import getLogger

from fastapi import APIRouter, HTTPException, Request, status

from app.core.settings import settings
from app.services.sse_broker import sse_broker
from app.services.training_service import build_training_update_event, training_service

logger = getLogger(__name__)
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# Replay-protection window; Replicate recommends five minutes.
WEBHOOK_TIMESTAMP_TOLERANCE_SECONDS = 300


def _verify_replicate_webhook(body: bytes, request: Request) -> None:
    """Raise 401 unless the request carries a valid, fresh Replicate signature."""
    if not settings.replicate_webhook_secret:
        if settings.environment == "development":
            logger.warning(
                "Replicate webhook secret not configured; skipping signature "
                "verification (development only)"
            )
            return
        logger.error("REPLICATE_WEBHOOK_SECRET is not set; rejecting unsigned webhook")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Webhook signature verification is not configured",
        )

    webhook_id = request.headers.get("webhook-id")
    webhook_timestamp = request.headers.get("webhook-timestamp")
    webhook_signature = request.headers.get("webhook-signature")
    if not webhook_id or not webhook_timestamp or not webhook_signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing webhook signature headers",
        )

    try:
        timestamp = int(webhook_timestamp)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook timestamp",
        ) from exc

    if abs(int(time.time()) - timestamp) > WEBHOOK_TIMESTAMP_TOLERANCE_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Webhook timestamp outside tolerance",
        )

    secret = settings.replicate_webhook_secret
    key = secret[6:] if secret.startswith("whsec_") else secret
    signed_content = f"{webhook_id}.{webhook_timestamp}.{body.decode('utf-8')}"
    expected_signature = base64.b64encode(
        hmac.new(
            key.encode("utf-8"),
            signed_content.encode("utf-8"),
            hashlib.sha256,
        ).digest()
    ).decode("utf-8")
    # Header format is a space-separated list of "<version>,<signature>" pairs.
    provided_signatures = [
        signature.split(",", 1)[1]
        for signature in webhook_signature.split()
        if "," in signature
    ]
    if not any(
        hmac.compare_digest(expected_signature, signature)
        for signature in provided_signatures
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )


@router.post("/replicate/training")
async def replicate_training_webhook(request: Request):
    """Apply a Replicate training status change and fan it out over SSE."""
    try:
        body = await request.body()
        _verify_replicate_webhook(body, request)
        payload = json.loads(body)
        logger.info("Received Replicate training webhook: %s", payload.get("id"))

        job = await training_service.handle_webhook(payload)

        if job is not None:
            await sse_broker.publish(
                user_id=job.user_id,
                event=build_training_update_event(job),
            )

        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error processing training webhook: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook processing failed",
        ) from exc
