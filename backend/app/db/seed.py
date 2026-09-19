"""Optional first-start seeding of an admin account into public.auth_users.

Called from the app lifespan in development (app/main.py) with a SQLAlchemy
session. Seeding is opt-in via INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD.
"""

from logging import getLogger

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import settings
from app.core.security import hash_password
from app.db.models import AuthUser

logger = getLogger(__name__)


async def seed_admin_user(db: AsyncSession) -> None:
    """Create the initial admin user if it does not already exist.

    Intentionally does NOT fall back to a default email or password: unless
    both `initial_admin_email` and `initial_admin_password` are set explicitly
    (see app/core/settings.py), seeding is skipped so that running with the
    shipped defaults never creates an account with a guessable password or
    for a domain the operator does not control.
    """
    if not settings.initial_admin_email or not settings.initial_admin_password:
        logger.info(
            "INITIAL_ADMIN_EMAIL/INITIAL_ADMIN_PASSWORD not both set - skipping "
            "admin account seeding. Set both in your .env to opt into a seeded "
            "admin account."
        )
        return

    email = settings.initial_admin_email.lower()
    result = await db.execute(select(AuthUser).where(AuthUser.email == email))
    existing = result.scalar_one_or_none()

    if existing:
        logger.info("Admin user already exists: %s", email)
        return

    admin = AuthUser(
        email=email,
        password_hash=hash_password(settings.initial_admin_password),
        display_name="Admin",
        username="admin",
        email_status="verified",
        admin_approval="approved",
        role="admin",
    )
    db.add(admin)
    await db.commit()
    logger.info("Initial admin user created: %s", email)
