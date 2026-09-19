"""Async SQLAlchemy engine and session factory for the auth tables.

Only `public.auth_users` (app/db/models.py) goes through SQLAlchemy; every other
table uses the Supabase REST client in app/db/session.py. The engine is built at
import time. If the DATABASE_URL host cannot be resolved via DNS and a
DATABASE_POOL_URL is configured, the Supabase session pooler is used instead;
this is a DNS-only check, so a host that resolves but is unreachable (for
example an IPv6-only direct host from an IPv4-only network) still needs
DATABASE_URL pointed at the pooler explicitly.
"""

from collections.abc import AsyncGenerator
from logging import getLogger
import socket
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.settings import settings

logger = getLogger(__name__)

# psycopg's server-side prepared statements break behind Supavisor/pgbouncer in
# transaction mode; disabling them is harmless on a direct connection too.
_CONNECT_ARGS = {"prepare_threshold": 0}


def _can_resolve_host(url: str) -> bool:
    """Check if the database host can be resolved via DNS."""
    try:
        parsed = urlparse(url.replace("+psycopg", ""))  # parse the raw URL
        host = parsed.hostname
        if host:
            socket.getaddrinfo(host, parsed.port or 5432)
            return True
    except (socket.gaierror, OSError):
        return False
    return False


def _create_engine():
    """Create the async engine, falling back to the session pooler if the direct
    host does not resolve."""
    primary_url = settings.async_database_url
    fallback_url = settings.async_database_pool_url

    if _can_resolve_host(primary_url):
        logger.info("Using direct database connection")
        return create_async_engine(
            primary_url, echo=settings.debug, connect_args=_CONNECT_ARGS
        )

    if fallback_url:
        logger.warning("Direct DB host unreachable, falling back to session pooler")
        return create_async_engine(
            fallback_url,
            echo=settings.debug,
            connect_args=_CONNECT_ARGS,
            poolclass=NullPool,  # Supavisor pools server-side; don't double-pool
        )

    # No fallback available: create the engine anyway and let it fail at query
    # time so the error surfaces where the connection is actually used.
    logger.warning("Direct DB host unreachable and no fallback configured")
    return create_async_engine(
        primary_url, echo=settings.debug, connect_args=_CONNECT_ARGS
    )


engine = _create_engine()
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


class Base(DeclarativeBase):
    """Declarative base for the SQLAlchemy models in app/db/models.py."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a session; rolls back on unhandled errors."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
