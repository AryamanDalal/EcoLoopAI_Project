"""Application settings loaded from the environment and a .env file.

`Settings` is a pydantic-settings model; the module-level `settings` instance
is imported everywhere else in the app. Which env file is read is decided at
import time: `.env.test` when TESTING=true (so the test suite never touches a
developer's real credentials), otherwise `.env`. Both live in the backend
directory (see app/config.py::BASE_DIR). Field names map to environment
variables case-insensitively (`supabase_url` <- SUPABASE_URL).
"""

import logging
import os
from typing import Optional

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import BASE_DIR

logger = logging.getLogger(__name__)

# Values shipped in this repository (the code default below and the example in
# .env.example). Anyone can read them, so a deployment that still uses one can
# have admin tokens forged against it.
_PLACEHOLDER_AUTH_SECRETS = frozenset(
    {"change-me-in-env", "generate-a-random-secret-key"}
)
_MIN_RECOMMENDED_SECRET_LENGTH = 32


def get_env_file() -> str:
    """Return the env file path: `.env.test` when TESTING=true, else `.env`."""
    testing = os.getenv("TESTING", "false").lower()
    if testing == "true":
        env_file = BASE_DIR / ".env.test"
    else:
        env_file = BASE_DIR / ".env"

    return str(env_file)


class Settings(BaseSettings):
    """Typed view of the backend configuration (see backend/.env.example)."""

    model_config = SettingsConfigDict(
        env_file=get_env_file(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App metadata
    project_name: str = "ecoLoop"
    debug: bool = False
    environment: str = "development"

    # Auth: dev-only bypass (see get_current_user_id in app/api/dependencies.py)
    dev_auth_bypass_enabled: bool = Field(
        default=False,
        description=(
            "DANGER: when true, unauthenticated requests to endpoints that "
            "depend on get_current_user_id are treated as a fixed placeholder "
            "user instead of being rejected. Local development convenience "
            "only — must default to False and never be set true in a "
            "deployed environment."
        ),
    )

    # Database (SQLAlchemy over psycopg; only used for public.auth_users)
    database_url: str
    database_pool_url: Optional[str] = Field(
        default=None,
        description=(
            "Supabase session-pooler URL. Used only when the DATABASE_URL host "
            "fails DNS resolution at startup (see app/db/database.py)."
        ),
    )

    # Supabase (REST client for every other table, plus Storage)
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str

    # API / CORS
    api_v1_prefix: str = "/api/v1"
    allowed_origins: str | list[str] = Field(default="http://localhost:3000")

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, v):
        """Parse ALLOWED_ORIGINS from a comma-separated string or a list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    # Upload limits
    max_upload_bytes: int = Field(
        default=10 * 1024 * 1024,
        description="Maximum accepted size of a single uploaded image, in bytes.",
    )

    # Models
    hf_token: Optional[str] = Field(
        default=None,
        description=(
            "HuggingFace token. Only needed for MODEL_PROVIDER=huggingface or "
            "for private LoRA repos; the CLIP model is public."
        ),
    )
    replicate_api_token: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("REPLICATE_API_TOKEN", "REPLICATE_TOKEN"),
    )
    model_provider: str = "replicate"
    replicate_model: str = Field(
        default="aryamandalal/sdxl_base_for_adapters:4da2be1d5d3f9feb73fed433021a39bb67d46845e7ef9a45c8bb7b47de8ee0cd",
        description="Replicate model ID (format: owner/name:version or owner/name)",
    )

    # Auth
    auth_secret_key: str = "change-me-in-env"
    auth_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 1 day

    # LoRA training & inference
    replicate_webhook_base_url: Optional[str] = Field(
        default=None,
        description=(
            "Public base URL of this backend, used to build the Replicate "
            "training webhook. Leave unset for local development (the status "
            "poller covers it); required for deployed environments. It must be "
            "None, not a placeholder, when unset: TrainingService only checks "
            "truthiness before registering the webhook with Replicate."
        ),
    )
    replicate_webhook_secret: Optional[str] = Field(
        default=None,
        description="Webhook signing secret from Replicate dashboard",
    )

    # NOTE: if you fork this project, replace these. The identifiers below
    # (replicate_username, replicate_model above, sdxl_dev_lora_model and the
    # trainer models) point at the original author's Replicate account and
    # deployed models. They are not secrets, just identifiers, but
    # replicate_username in particular MUST be the account that owns
    # REPLICATE_API_TOKEN: trained LoRAs are pushed to
    # <replicate_username>/<model-name>, and Replicate rejects the request
    # with a permissions error otherwise.
    replicate_username: str = Field(
        default="aryamandalal",
        description=(
            "Replicate account that owns training destinations. Required for "
            "LoRA training; must match the owner of REPLICATE_API_TOKEN."
        ),
    )
    replicate_model_visibility: str = Field(
        default="private",
        description=(
            "Visibility of destination models created for training jobs "
            "('private' or 'public')."
        ),
    )

    # LoRA inference models
    flux_dev_lora_model: str = "black-forest-labs/flux-dev-lora"
    sdxl_dev_lora_model: str = (
        "aryamandalal/sdxl_base_for_adapters:4da2be1d5d3f9feb73fed433021a39bb67d46845e7ef9a45c8bb7b47de8ee0cd"
    )

    # Flux trainer - official Replicate fast trainer (~2 min training time)
    flux_trainer_model: str = (
        "replicate/fast-flux-trainer:f463fbfc97389e10a2f443a8a84b6953b1058eafbf0c9af4d84457ff07cb04db"
    )

    # Official stability-ai/sdxl model, which has training support
    sdxl_trainer_model: str = (
        "stability-ai/sdxl:7762fd07cf82c948538e41f63f77d685e02b063e37e496e96eefd46c929f9bdc"
    )

    # Training cost estimates (for display purposes)
    flux_training_cost_estimate: float = 1.50
    sdxl_training_cost_estimate: float = 0.70

    # Email (verification / approval notifications). With none of the
    # provider credentials set, emails are logged to the console.
    resend_api_key: Optional[str] = None
    email_from: str = "EcoLoop <onboarding@resend.dev>"
    smtp_email: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    frontend_url: str = "http://localhost:3000"

    # Initial admin (for seed). seed_admin_user() (app/db/seed.py) creates the
    # account only when BOTH values are set explicitly; there is deliberately
    # no default email or password, so running with the shipped defaults
    # never creates an account for a domain the operator does not control or
    # with a guessable, publicly-documented password.
    initial_admin_email: Optional[str] = None
    initial_admin_password: Optional[str] = None

    # Email verification
    email_verification_expire_hours: int = 48

    @model_validator(mode="after")
    def _check_auth_secret_key(self) -> "Settings":
        """Refuse placeholder JWT secrets outside development; warn on short ones.

        Length is only a warning, not an error, because existing deployments
        may already run with shorter keys and must keep starting.
        """
        if (
            self.environment != "development"
            and self.auth_secret_key in _PLACEHOLDER_AUTH_SECRETS
        ):
            raise ValueError(
                "AUTH_SECRET_KEY is still a placeholder value. Outside "
                "development it must be a random secret, e.g. "
                "python -c 'import secrets; print(secrets.token_urlsafe(32))'"
            )
        if len(self.auth_secret_key) < _MIN_RECOMMENDED_SECRET_LENGTH:
            logger.warning(
                "AUTH_SECRET_KEY is shorter than %d characters; use a longer "
                "random value.",
                _MIN_RECOMMENDED_SECRET_LENGTH,
            )
        return self

    @staticmethod
    def _to_async_url(url: str) -> str:
        """Convert a postgresql:// URL to the async postgresql+psycopg:// form."""
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def async_database_url(self) -> str:
        """Primary async database URL (direct connection)."""
        return self._to_async_url(self.database_url)

    @property
    def async_database_pool_url(self) -> Optional[str]:
        """Fallback async database URL (session pooler), if configured."""
        if self.database_pool_url:
            return self._to_async_url(self.database_pool_url)
        return None


settings = Settings()
