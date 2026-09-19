"""Fire-and-forget task helper that keeps background coroutines alive.

The asyncio event loop holds only weak references to tasks, so a task created
with ``asyncio.create_task`` and then dropped can be garbage-collected before it
finishes (a documented CPython pitfall). Request handlers and startup hooks
that kick off background work (image generation, training pollers, startup
reconciliation) must therefore hold a strong reference until the task is done.
``spawn`` centralises that bookkeeping.
"""

from __future__ import annotations

import asyncio
from logging import getLogger
from typing import Coroutine, Any

logger = getLogger(__name__)

# Strong references to in-flight tasks; entries remove themselves on completion.
_background_tasks: set[asyncio.Task[Any]] = set()


def _on_done(task: asyncio.Task[Any]) -> None:
    _background_tasks.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        # Background coroutines are expected to handle their own errors; anything
        # that escapes would otherwise only surface as "Task exception was never
        # retrieved" at interpreter shutdown.
        logger.error(
            "Background task %s failed: %s", task.get_name(), exc, exc_info=exc
        )


def spawn(
    coro: Coroutine[Any, Any, Any], *, name: str | None = None
) -> asyncio.Task[Any]:
    """Schedule ``coro`` on the running loop and keep it referenced until it finishes."""
    task = asyncio.create_task(coro, name=name)
    _background_tasks.add(task)
    task.add_done_callback(_on_done)
    return task
