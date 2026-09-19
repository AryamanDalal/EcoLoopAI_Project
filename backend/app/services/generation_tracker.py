"""In-memory tracker for background image generation jobs.

Stores generation status so that:
1. The polling fallback endpoint can return results if SSE disconnects
2. Background tasks can update status after the HTTP 202 response is sent

Entries expire ``TTL_SECONDS`` after their *last status change*, not their
creation, so a slow generation (Replicate's 300 s timeout plus upload retries
and CLIP scoring) stays visible to the polling fallback until it finishes.
State is per-process; a multi-worker deployment would need a shared store.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional
from uuid import UUID

from logging import getLogger

logger = getLogger(__name__)

TTL_SECONDS = 300  # 5 minutes


class GenerationTracker:
    """Process-local status map keyed by generation id."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = {}
        self._cleanup_task: Optional[asyncio.Task] = None

    def set_status(
        self,
        generation_id: UUID | str,
        status: str,
        **kwargs: Any,
    ) -> None:
        key = str(generation_id)
        entry = self._store.get(key, {})
        entry.update(
            status=status,
            updated_at=time.monotonic(),
            **kwargs,
        )
        if "created_at" not in entry:
            entry["created_at"] = time.monotonic()
        self._store[key] = entry
        logger.info(
            "Generation tracker updated generation_id=%s status=%s", key, status
        )

    def get_status(self, generation_id: UUID | str) -> Optional[dict[str, Any]]:
        entry = self._store.get(str(generation_id))
        if entry is None:
            return None
        # Return a copy without internal timing fields
        return {k: v for k, v in entry.items() if k not in ("created_at", "updated_at")}

    def start_cleanup_loop(self) -> None:
        """Start the expiry loop once; the task reference is kept on the instance."""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def _cleanup_loop(self) -> None:
        while True:
            await asyncio.sleep(60)
            now = time.monotonic()
            expired = [
                k
                for k, v in self._store.items()
                if now - v.get("updated_at", v.get("created_at", now)) > TTL_SECONDS
            ]
            for k in expired:
                del self._store[k]
            if expired:
                logger.debug("Cleaned up %d expired generation entries", len(expired))


generation_tracker = GenerationTracker()
