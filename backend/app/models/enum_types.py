"""Python mirrors of the Postgres enum types the app reads and writes.

Only `image_status` is used by the code. The other enums defined in
supabase/migrations/20251020_db_schema.sql (`user_role` on the legacy
public.users table, `activity_type`) are not mirrored here: the API's auth
roles are the plain strings 'user'/'admin' on auth_users.role, and nothing
writes activity_log yet.
"""

from __future__ import annotations

from enum import Enum


class PublicImageStatusEnum(str, Enum):
    """Lifecycle of an image through CLIP screening and human rating."""

    PENDING_CLIP = "pending_clip"
    CLIP_PASSED = "clip_passed"
    CLIP_FAILED = "clip_failed"
    IN_RATING = "in_rating"
    APPROVED = "approved"
    REJECTED = "rejected"
