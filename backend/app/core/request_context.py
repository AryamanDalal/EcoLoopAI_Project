"""Per-request context shared with the service layer.

The request-logging middleware in app/main.py binds the X-Request-ID of the
current request here so that services, which never see the Request object,
can include it in their log lines (`get_request_id()`). A ContextVar rather
than a global is used so concurrent requests on the same event loop do not
see each other's IDs.
"""

from __future__ import annotations

from contextvars import ContextVar, Token


_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def bind_request_id(request_id: str) -> Token[str | None]:
    """Set the current request id; pass the returned token to reset_request_id."""
    return _request_id_var.set(request_id)


def get_request_id() -> str | None:
    """Return the request id bound for the current context, if any."""
    return _request_id_var.get()


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request id (called when the request finishes)."""
    _request_id_var.reset(token)
