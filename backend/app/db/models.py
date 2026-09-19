"""SQLAlchemy model for the app's own account table, `public.auth_users`.

Auth data (email, password hash, verification/approval status, role) lives in
a custom table, not in Supabase's built-in `auth.users`. The project originally
used Supabase Auth (`public.users` rows were foreign-keyed to `auth.users`) and
later moved to a self-built JWT auth system (app/core/security.py,
app/services/user_service.py); see
supabase/migrations/20251102_refactor_users_to_auth_fk.sql and
20260324_fix_auth_users_fk_constraints.sql for the FK re-pointing.

Two data-access stacks share the database. `auth_users` is read and written
through SQLAlchemy over psycopg (app/db/database.py) because the auth flow
wants transactional row access; every other table goes through the Supabase
REST client (app/db/session.py, app/db/supabase/). The schema authority for
both is the SQL in backend/supabase/migrations/ -- `auth_users` is created by
20260312_create_auth_users.sql, which must mirror this model exactly. When
ENVIRONMENT=development, app startup additionally runs
`Base.metadata.create_all` as a safety net for databases that predate that
migration; it never alters existing tables.
"""

import uuid
from datetime import datetime

from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class AuthUser(Base):
    """One account. `role` is 'user' or 'admin'; `email_status` and
    `admin_approval` are 'pending'/'verified' and 'pending'/'approved'/'rejected'
    strings, gating login (see app/services/user_service.py)."""

    __tablename__ = "auth_users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    organization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(50), default="local")
    provider_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_status: Mapped[str] = mapped_column(String(20), default="pending")
    admin_approval: Mapped[str] = mapped_column(String(20), default="pending")
    role: Mapped[str] = mapped_column(String(20), default="user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
