"""Development-only safety net for a fresh local Supabase stack.

The schema and seed data are owned by ``backend/supabase/migrations`` and
``backend/supabase/seed.sql``, applied with ``supabase db reset``. This module
does not duplicate any of that. It covers the two things that ``db reset`` does
not guarantee and that the app cannot run without:

1. the storage buckets (``Images``, ``training-files``) exist, and
2. the local dev user (``dev@ecoloop.local``) exists in ``public.auth_users``
   with a ``public.users`` profile row, so that login and the dev auth bypass
   (``app/api/dependencies.py``) work even if ``seed.sql`` was never applied.

It runs only when ``settings.environment == "development"`` and the database
host is localhost, so it can never touch a hosted project.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any
from urllib.parse import urlparse

import psycopg

from app.core.settings import settings
from app.services.supabase_storage_service import supabase_storage

logger = logging.getLogger(__name__)

# The same identity as supabase/seed.sql, app/api/dependencies.DEFAULT_USER_ID
# and frontend/e2e/smoke.spec.ts. Keep all four in sync.
DEFAULT_USER_ID = uuid.UUID("155f77ff-b1f2-40d4-9b7d-d37884f04b8d")
DEFAULT_USER = {
    "email": "dev@ecoloop.local",
    "display_name": "Dev User",
    "username": "dev_user",
    "role": "researcher",
    "organization": "EcoLoop Development",
    "bio": "Default development user for testing",
}
# bcrypt hash of the placeholder password "local-dev-only-changeme"
# (identical to the one in supabase/seed.sql).
DEFAULT_USER_PASSWORD_HASH = (
    "$2b$12$VSnX.TS39GEmdWm0LJbJtussjvxGubXay7fz.xvCl8ejV4mStrv1y"
)


def bootstrap_local_stack() -> None:
    """Ensure storage buckets and the dev user exist on a local dev stack."""
    if settings.environment != "development":
        return

    supabase_storage.ensure_bucket_ready()
    supabase_storage.ensure_training_bucket_ready()

    if not _should_bootstrap_database():
        return

    try:
        with psycopg.connect(settings.database_url, autocommit=True) as conn:
            _ensure_default_user(conn)
    except Exception as exc:
        logger.error("Failed to ensure the local development user: %s", exc)


def _should_bootstrap_database() -> bool:
    database_url = getattr(settings, "database_url", "")
    if not database_url:
        return False

    parsed = urlparse(database_url)
    host = (parsed.hostname or "").lower()
    return host in {"127.0.0.1", "localhost"}


def _ensure_default_user(conn: psycopg.Connection[Any]) -> None:
    """Insert the dev user into public.auth_users and its public.users profile.

    ``auth_users`` is never updated on conflict so a password changed locally
    survives restarts. The ``on_auth_user_created`` trigger normally creates the
    ``users`` row; the explicit upsert fills in the profile fields either way.
    """
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                INSERT INTO public.auth_users (
                    id, email, password_hash, display_name, username,
                    role, email_status, admin_approval
                )
                VALUES (%s, %s, %s, %s, %s, %s, 'verified', 'approved')
                ON CONFLICT (id) DO NOTHING;
                """,
                (
                    str(DEFAULT_USER_ID),
                    DEFAULT_USER["email"],
                    DEFAULT_USER_PASSWORD_HASH,
                    DEFAULT_USER["display_name"],
                    DEFAULT_USER["username"],
                    DEFAULT_USER["role"],
                ),
            )
        except psycopg.errors.UndefinedTable:
            logger.warning(
                "public.auth_users does not exist; run `supabase db reset` from "
                "backend/ to apply migrations. Skipping dev user bootstrap."
            )
            return
        except Exception as exc:
            logger.error("Failed to upsert default auth user: %s", exc)
            return

        try:
            cur.execute(
                """
                INSERT INTO public.users (id, username, role, organization, bio)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    username = EXCLUDED.username,
                    role = EXCLUDED.role,
                    organization = EXCLUDED.organization,
                    bio = EXCLUDED.bio,
                    updated_at = NOW();
                """,
                (
                    str(DEFAULT_USER_ID),
                    DEFAULT_USER["username"],
                    DEFAULT_USER["role"],
                    DEFAULT_USER["organization"],
                    DEFAULT_USER["bio"],
                ),
            )
        except psycopg.errors.UndefinedTable:
            logger.warning(
                "public.users does not exist; run `supabase db reset` from backend/."
            )
        except Exception as exc:
            logger.error("Failed to ensure default development profile: %s", exc)
