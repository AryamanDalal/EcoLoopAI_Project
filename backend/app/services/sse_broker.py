"""Server-Sent Events broker for real-time updates.

Manages per-user subscriber queues so that backend events (e.g. training
status changes from webhooks) are pushed to all connected SSE clients
for that user instantly. Queues are bounded (``SUBSCRIBER_QUEUE_MAXSIZE``) so a
client that stops reading loses events rather than growing memory without limit.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import AsyncGenerator
from uuid import UUID

from logging import getLogger

logger = getLogger(__name__)

SUBSCRIBER_QUEUE_MAXSIZE = 256


class SSEBroker:
    """
    In-memory pub/sub broker for SSE events.

    Each subscriber gets its own asyncio.Queue keyed by (user_id, subscriber_id).
    publish() fans out to every queue belonging to the target user.
    subscribe() yields events from a queue and cleans up on disconnect.
    """

    def __init__(self) -> None:
        # user_id -> set of asyncio.Queue instances
        self._subscribers: dict[UUID, set[asyncio.Queue]] = defaultdict(set)

    async def subscribe(self, user_id: UUID) -> AsyncGenerator[dict, None]:
        """
        Create a new subscription for a user.

        Yields dicts representing SSE events. The caller is responsible for
        formatting them as SSE text (data: ...\n\n).

        Automatically removes the queue when the client disconnects (generator
        is garbage-collected or explicitly closed).
        """
        queue: asyncio.Queue = asyncio.Queue(maxsize=SUBSCRIBER_QUEUE_MAXSIZE)
        self._subscribers[user_id].add(queue)
        logger.info(
            "SSE subscriber added for user %s (total: %d)",
            user_id,
            len(self._subscribers[user_id]),
        )

        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            # Cleanup on disconnect
            self._subscribers[user_id].discard(queue)
            if not self._subscribers[user_id]:
                del self._subscribers[user_id]
            logger.info("SSE subscriber removed for user %s", user_id)

    async def publish(self, user_id: UUID, event: dict) -> None:
        """
        Push an event to every active subscriber for *user_id*.

        Non-blocking: if a subscriber's queue is full the event is dropped
        for that subscriber (prevents one slow client from blocking others).
        """
        queues = self._subscribers.get(user_id)
        if not queues:
            logger.info(
                "SSE publish dropped; no active subscribers for user=%s event_type=%s",
                user_id,
                event.get("type", "message"),
            )
            return

        logger.info(
            "Publishing SSE event user=%s subscribers=%d event_type=%s",
            user_id,
            len(queues),
            event.get("type", "message"),
        )
        for queue in queues:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning("SSE queue full for user %s, dropping event", user_id)

    @property
    def active_connections(self) -> int:
        """Total number of active SSE subscriptions across all users."""
        return sum(len(qs) for qs in self._subscribers.values())


# Singleton imported by endpoints and services
sse_broker = SSEBroker()
