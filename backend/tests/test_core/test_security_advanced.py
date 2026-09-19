"""Advanced security tests: password hashing, email tokens, edge cases."""

from datetime import timedelta, datetime, UTC
from uuid import uuid4

from jose import jwt

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
    create_email_verification_token,
    decode_email_verification_token,
)
from app.core.settings import settings


# ======================================================================== #
# Password hashing
# ======================================================================== #


class TestPasswordHashing:
    """Tests for bcrypt password hashing and verification."""

    def test_hash_password_returns_bcrypt_hash(self):
        hashed = hash_password("hunter2")
        assert hashed.startswith("$2b$") or hashed.startswith("$2a$")

    def test_hash_password_produces_different_hashes_for_same_input(self):
        h1 = hash_password("same-password")
        h2 = hash_password("same-password")
        assert h1 != h2  # bcrypt salts each hash differently

    def test_verify_password_roundtrip(self):
        password = "correct-horse-battery-staple"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True

    def test_verify_password_rejects_wrong_password(self):
        hashed = hash_password("real-password")
        assert verify_password("wrong-password", hashed) is False

    def test_verify_password_rejects_empty_string(self):
        hashed = hash_password("non-empty")
        assert verify_password("", hashed) is False

    def test_hash_password_handles_unicode(self):
        password = "whale-song-ὀb-melody"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True

    def test_hash_password_handles_long_password(self):
        # bcrypt truncates at 72 bytes, but the API should still work
        password = "a" * 200
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True


# ======================================================================== #
# Email verification tokens
# ======================================================================== #


class TestEmailVerificationTokens:
    """Tests for email verification token creation and decoding."""

    def test_create_and_decode_roundtrip(self):
        user_id = str(uuid4())
        token = create_email_verification_token(user_id)
        assert decode_email_verification_token(token) == user_id

    def test_token_contains_purpose_claim(self):
        user_id = str(uuid4())
        token = create_email_verification_token(user_id)
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["purpose"] == "email_verification"
        assert payload["sub"] == user_id

    def test_decode_rejects_token_without_purpose(self):
        """A regular access token (no 'purpose') should not pass email decode."""
        token = create_access_token({"sub": str(uuid4())})
        assert decode_email_verification_token(token) is None

    def test_decode_rejects_token_with_wrong_purpose(self):
        token = create_access_token({"sub": str(uuid4()), "purpose": "password_reset"})
        assert decode_email_verification_token(token) is None

    def test_decode_rejects_expired_email_token(self):
        user_id = str(uuid4())
        # Create an already-expired token
        token = create_access_token(
            {"sub": user_id, "purpose": "email_verification"},
            expires_delta=timedelta(seconds=-1),
        )
        assert decode_email_verification_token(token) is None

    def test_email_token_uses_configured_expiration(self):
        user_id = str(uuid4())
        before = datetime.now(UTC)
        token = create_email_verification_token(user_id)
        after = datetime.now(UTC)

        payload = decode_access_token(token)
        assert payload is not None
        exp = payload["exp"]

        expected_hours = settings.email_verification_expire_hours
        # JWT exp is an integer (seconds), so floor the min boundary
        min_exp = int((before + timedelta(hours=expected_hours)).timestamp())
        max_exp = int((after + timedelta(hours=expected_hours)).timestamp()) + 1
        assert min_exp <= exp <= max_exp


# ======================================================================== #
# Malformed / tampered tokens
# ======================================================================== #


class TestMalformedTokens:
    """Edge-case tests for decode_access_token with bad input."""

    def test_empty_string(self):
        assert decode_access_token("") is None

    def test_random_garbage(self):
        assert decode_access_token("not.a.jwt.at.all") is None

    def test_none_like_string(self):
        assert decode_access_token("null") is None

    def test_single_segment(self):
        assert decode_access_token("onlyone") is None

    def test_two_segments(self):
        assert decode_access_token("header.payload") is None

    def test_valid_header_bad_payload(self):
        # Valid base64-encoded header but completely invalid payload
        assert decode_access_token("eyJhbGciOiJIUzI1NiJ9.!!!invalid!!!.sig") is None

    def test_token_signed_with_wrong_key(self):
        payload = {"sub": "hacker", "exp": datetime.now(UTC) + timedelta(hours=1)}
        bad_token = jwt.encode(payload, "wrong-secret-key", algorithm="HS256")
        assert decode_access_token(bad_token) is None

    def test_token_with_different_algorithm(self):
        """Token encoded with a different algorithm should be rejected."""
        payload = {"sub": "hacker", "exp": datetime.now(UTC) + timedelta(hours=1)}
        bad_token = jwt.encode(payload, settings.auth_secret_key, algorithm="HS384")
        assert decode_access_token(bad_token) is None

    def test_expired_token_returns_none(self):
        token = create_access_token(
            {"sub": "expired-user"}, expires_delta=timedelta(seconds=-10)
        )
        assert decode_access_token(token) is None

    def test_token_without_exp_claim_is_decodable(self):
        """jose does not require 'exp'; a token without it decodes normally."""
        token = jwt.encode(
            {"sub": "no-exp"},
            settings.auth_secret_key,
            algorithm=settings.auth_algorithm,
        )
        result = decode_access_token(token)
        assert result is not None
        assert result["sub"] == "no-exp"


# ======================================================================== #
# Token expiration boundary tests
# ======================================================================== #


class TestTokenExpiration:
    """Tests for token expiration timing."""

    def test_token_with_very_short_expiry(self):
        # JWT exp resolution is 1 second, so use a negative delta to guarantee expiry
        token = create_access_token(
            {"sub": "short"}, expires_delta=timedelta(seconds=-1)
        )
        assert decode_access_token(token) is None

    def test_token_with_long_expiry(self):
        token = create_access_token(
            {"sub": "long-lived"}, expires_delta=timedelta(days=365)
        )
        decoded = decode_access_token(token)
        assert decoded is not None
        assert decoded["sub"] == "long-lived"

    def test_default_expiry_uses_settings(self):
        before = datetime.now(UTC)
        token = create_access_token({"sub": "default"})
        after = datetime.now(UTC)

        decoded = decode_access_token(token)
        assert decoded is not None

        exp = decoded["exp"]
        # JWT exp is an integer (seconds), so floor/ceil the boundaries
        min_exp = int(
            (
                before + timedelta(minutes=settings.access_token_expire_minutes)
            ).timestamp()
        )
        max_exp = (
            int(
                (
                    after + timedelta(minutes=settings.access_token_expire_minutes)
                ).timestamp()
            )
            + 1
        )
        assert min_exp <= exp <= max_exp

    def test_create_access_token_does_not_mutate_input(self):
        data = {"sub": "user", "extra": "value"}
        original = data.copy()
        create_access_token(data)
        assert data == original  # 'exp' should NOT be added to the input dict
