"""Password hashing and JWT helpers for the app's own auth system.

The backend does not use Supabase Auth: accounts live in public.auth_users
(app/db/models.py) and this module signs/verifies the HS256 tokens the API
issues (access tokens and single-purpose email-verification tokens) with
`settings.auth_secret_key`. Passwords are hashed with bcrypt.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import bcrypt
from jose import JWTError, jwt

from app.core.settings import settings

# bcrypt's underlying algorithm only uses the first 72 bytes of the input,
# and recent versions of the `bcrypt` package raise a ValueError instead of
# silently truncating longer passwords. We truncate explicitly so arbitrarily
# long (but still valid) passwords don't crash registration/login.
_BCRYPT_MAX_BYTES = 72


def create_access_token(
    data: Dict[str, Any], expires_delta: timedelta | None = None
) -> str:
    """Sign `data` as a JWT with an `exp` claim (default: access-token lifetime)."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(
        to_encode, settings.auth_secret_key, algorithm=settings.auth_algorithm
    )


def decode_access_token(token: str) -> Dict[str, Any] | None:
    """Return the token payload, or None if it is invalid, tampered or expired."""
    try:
        return jwt.decode(
            token, settings.auth_secret_key, algorithms=[settings.auth_algorithm]
        )
    except JWTError:
        return None


def _to_bcrypt_bytes(password: str) -> bytes:
    """Encode a password to UTF-8 and truncate to bcrypt's 72-byte limit."""
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    """Return a salted bcrypt hash of `password`."""
    return bcrypt.hashpw(_to_bcrypt_bytes(password), bcrypt.gensalt()).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check `plain_password` against a bcrypt hash produced by hash_password."""
    return bcrypt.checkpw(_to_bcrypt_bytes(plain_password), hashed_password.encode())


def create_email_verification_token(user_id: str) -> str:
    """Issue a token that only decode_email_verification_token will accept.

    The `purpose` claim keeps a leaked verification link from doubling as an
    API access token and vice versa.
    """
    return create_access_token(
        {"sub": user_id, "purpose": "email_verification"},
        expires_delta=timedelta(hours=settings.email_verification_expire_hours),
    )


def decode_email_verification_token(token: str) -> str | None:
    """Return the user id from a valid email-verification token, else None."""
    payload = decode_access_token(token)
    if payload and payload.get("purpose") == "email_verification":
        return payload.get("sub")
    return None
