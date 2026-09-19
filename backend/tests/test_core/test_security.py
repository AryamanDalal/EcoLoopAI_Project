"""Tests for JWT access-token creation and decoding (app.core.security)."""

from datetime import timedelta, datetime, UTC

from app.core.security import (
    create_access_token,
    decode_access_token,
)


class TestAccessToken:
    def test_create_access_token_with_default_expiry(self):
        """Test creating access token with default expiration"""
        data = {"sub": "test@example.com", "user_id": "123"}
        token = create_access_token(data)

        assert token is not None
        assert isinstance(token, str)

        decoded = decode_access_token(token)
        assert decoded is not None
        assert decoded["sub"] == "test@example.com"
        assert decoded["user_id"] == "123"
        assert "exp" in decoded

    def test_create_access_token_with_custom_expiry(self):
        """Test creating access token with custom expiration"""
        data = {"sub": "test@example.com"}
        custom_delta = timedelta(hours=2)
        token = create_access_token(data, expires_delta=custom_delta)

        assert token is not None

        decoded = decode_access_token(token)
        assert decoded is not None
        assert "exp" in decoded

    def test_create_access_token_preserves_data(self):
        """Test that all provided data is preserved in token"""
        data = {
            "sub": "user@example.com",
            "user_id": "abc-123",
            "role": "admin",
            "permissions": ["read", "write"],
        }
        token = create_access_token(data)

        decoded = decode_access_token(token)
        assert decoded is not None
        assert decoded["sub"] == data["sub"]
        assert decoded["user_id"] == data["user_id"]
        assert decoded["role"] == data["role"]
        assert decoded["permissions"] == data["permissions"]

    def test_create_access_token_expiry_calculation(self):
        """Test that expiry is calculated correctly"""
        data = {"sub": "test@example.com"}
        custom_delta = timedelta(minutes=30)

        # Create token with custom delta
        before_creation = datetime.now(UTC)
        token = create_access_token(data, expires_delta=custom_delta)
        after_creation = datetime.now(UTC)

        decoded = decode_access_token(token)
        assert decoded is not None

        # Verify expiry is approximately correct (within a reasonable range)
        expected_min = (before_creation - custom_delta).timestamp()
        expected_max = (after_creation + custom_delta).timestamp()
        assert expected_min <= decoded["exp"] <= expected_max

    def test_decode_valid_token(self):
        """Test decoding a valid token"""
        data = {"sub": "test@example.com", "user_id": "123"}
        token = create_access_token(data)

        decoded = decode_access_token(token)

        assert decoded is not None
        assert decoded["sub"] == "test@example.com"
        assert decoded["user_id"] == "123"

    def test_decode_invalid_token(self):
        """Test decoding an invalid token returns None"""
        invalid_token = "invalid.token.string"

        decoded = decode_access_token(invalid_token)

        assert decoded is None

    def test_decode_expired_token(self):
        """Test decoding an expired token returns None"""
        data = {"sub": "test@example.com"}
        # Create token that expires immediately
        token = create_access_token(data, expires_delta=timedelta(seconds=-1))

        decoded = decode_access_token(token)

        assert decoded is None

    def test_decode_malformed_token(self):
        """Test decoding a malformed token returns None"""
        # Token with wrong structure/signature
        malformed_token = (
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ0ZXN0In0.wrong_signature"
        )

        decoded = decode_access_token(malformed_token)

        assert decoded is None
