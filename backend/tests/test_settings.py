"""Tests for app.core.settings: .env.test loading and the auth-secret guard."""

import pytest
from pydantic import ValidationError

from app.core.settings import Settings, settings

# Minimal required fields so Settings() can be built without any env file.
_REQUIRED = {
    "database_url": "postgresql://postgres:postgres@127.0.0.1:54322/postgres",
    "supabase_url": "http://127.0.0.1:54321",
    "supabase_anon_key": "anon",
    "supabase_service_role_key": "service",
}


def test_settings_loading():
    """Test that settings load correctly from .env.test file"""
    assert settings.project_name == "ecoLoop"
    assert settings.environment == "development"
    assert settings.debug is True
    assert settings.database_url is not None
    assert settings.supabase_url is not None
    assert settings.supabase_anon_key is not None
    assert settings.supabase_service_role_key is not None


def test_database_settings():
    """Test that database settings are loaded"""
    assert settings.database_url.startswith("postgresql://")
    assert "127.0.0.1:54322" in settings.database_url


def test_optional_settings():
    """Test optional settings"""
    assert settings.hf_token is not None  # Should be loaded from .env.test
    # Unset means "no webhook"; a placeholder here would be sent to Replicate.
    assert settings.replicate_webhook_base_url is None


def test_api_settings():
    """Test API configuration settings"""
    assert settings.api_v1_prefix == "/api/v1"
    assert isinstance(settings.allowed_origins, list)
    assert "http://localhost:3000" in settings.allowed_origins


@pytest.mark.parametrize(
    "placeholder", ["change-me-in-env", "generate-a-random-secret-key"]
)
def test_placeholder_auth_secret_rejected_outside_development(placeholder):
    with pytest.raises(ValidationError, match="AUTH_SECRET_KEY"):
        Settings(
            _env_file=None,
            environment="production",
            auth_secret_key=placeholder,
            **_REQUIRED,
        )


def test_placeholder_auth_secret_allowed_in_development():
    cfg = Settings(
        _env_file=None,
        environment="development",
        auth_secret_key="change-me-in-env",
        **_REQUIRED,
    )
    assert cfg.auth_secret_key == "change-me-in-env"


def test_short_auth_secret_only_warns(caplog):
    """Short keys are tolerated (existing deployments) but logged."""
    with caplog.at_level("WARNING", logger="app.core.settings"):
        cfg = Settings(
            _env_file=None,
            environment="production",
            auth_secret_key="short-but-not-a-placeholder",
            **_REQUIRED,
        )
    assert cfg.auth_secret_key == "short-but-not-a-placeholder"
    assert any("shorter than" in rec.getMessage() for rec in caplog.records)
