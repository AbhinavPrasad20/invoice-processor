from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All external API keys are Optional.
    App runs in mock/simulation mode when absent.
    Set values in .env to activate real integrations.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────────────────────────
    app_env: str = "development"
    app_secret_key: str = "dev-secret-change-in-production"
    app_base_url: str = "http://localhost:8000"
    app_default_language: str = "de"

    # ── Anthropic — Optional: mock extraction used if not set ─────────────────
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-6"
    anthropic_max_tokens: int = 2048

    # ── AWS S3 — Optional: local reference used if not set ────────────────────
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_s3_bucket_name: str = "invoices"
    aws_s3_region: str = "eu-central-1"
    aws_s3_prefix: str = "invoices"           # folder prefix inside bucket
    aws_s3_presign_expiry_seconds: int = 900  # 15 min pre-signed URL TTL

    # ── Gmail — Optional: polling disabled if not set ─────────────────────────
    gmail_credentials_file: str = "secrets/gmail_credentials.json"
    gmail_token_file: str = "secrets/gmail_token.json"
    gmail_poll_interval_hours: int = 6
    gmail_target_address: str | None = None   # inbox to monitor
    gmail_label_filter: str | None = None     # optional Gmail label to scope

    # ── Dynamics 365 F&O — Optional: D365 check skipped if not set ───────────
    d365_tenant_id: str | None = None
    d365_client_id: str | None = None
    d365_client_secret: str | None = None
    d365_environment_url: str | None = None   # e.g. https://org.operations.dynamics.com
    d365_api_version: str = "1.0"

    # ── Security ──────────────────────────────────────────────────────────────
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    allowed_origins: str = "http://localhost:8000"

    # ── Limits ────────────────────────────────────────────────────────────────
    max_pdf_size_mb: int = 20
    max_pdf_pages: int = 10       # pages sent to Claude; pages beyond this are skipped
    max_daily_invoices: int = 200

    # ── Derived ───────────────────────────────────────────────────────────────
    @property
    def max_pdf_size_bytes(self) -> int:
        return self.max_pdf_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def has_anthropic(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def has_s3(self) -> bool:
        return bool(self.aws_access_key_id and self.aws_secret_access_key)

    @property
    def has_gmail(self) -> bool:
        import os
        return os.path.exists(self.gmail_credentials_file)

    @property
    def has_d365(self) -> bool:
        return bool(
            self.d365_tenant_id
            and self.d365_client_id
            and self.d365_client_secret
            and self.d365_environment_url
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
