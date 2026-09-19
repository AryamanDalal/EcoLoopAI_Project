"""Server-Sent Events endpoint for real-time updates.

A single ``/sse/events`` stream carries every event type (training updates,
image generation progress) for the authenticated user. Heartbeat comments are
interleaved so idle connections survive proxies and load balancers that close
silent sockets.
"""

from __future__ import annotations

import asyncio
import json
from logging import getLogger

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import UUID4

from app.api.dependencies import get_current_user_id
from app.services.sse_broker import sse_broker

logger = getLogger(__name__)
router = APIRouter(prefix="/sse", tags=["sse"])

HEARTBEAT_INTERVAL_SECONDS = 15


async def _event_stream(user_id: UUID4):
    """Yield SSE-formatted text, interleaving broker events with heartbeats."""
    subscription = sse_broker.subscribe(user_id)
    subscriber = subscription.__aiter__()

    try:
        while True:
            try:
                event = await asyncio.wait_for(
                    subscriber.__anext__(),
                    timeout=HEARTBEAT_INTERVAL_SECONDS,
                )
                event_type = event.get("type", "message")
                data = json.dumps(event)
                yield f"event: {event_type}\ndata: {data}\n\n"

            except asyncio.TimeoutError:
                # SSE comment line: ignored by clients, keeps the socket warm.
                yield ": heartbeat\n\n"

            except StopAsyncIteration:
                break

    except asyncio.CancelledError:
        # Client disconnected; the broker's own finally block unsubscribes.
        pass
    finally:
        await subscription.aclose()


def _sse_response(user_id: UUID4) -> StreamingResponse:
    return StreamingResponse(
        _event_stream(user_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Nginx would otherwise buffer the stream
        },
    )


@router.get("/events")
async def stream_all_events(
    user_id: UUID4 = Depends(get_current_user_id),
):
    """Unified SSE stream for all real-time events.

    Connect with:
        curl -N -H "Authorization: Bearer <token>" /api/v1/sse/events

    Event types:
        training_update: training job status change
        image_generation_started: image generation kicked off
        image_generation_completed: image ready (includes image_url)
        image_generation_failed: generation error (includes error message)
    """
    logger.info("SSE /events connection opened for user %s", user_id)
    return _sse_response(user_id)
