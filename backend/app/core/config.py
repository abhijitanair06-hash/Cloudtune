from urllib.parse import urlsplit

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CloudTune API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True

    database_url: str = (
        "postgresql+asyncpg://cloudtune:"
        "cloudtune_dev_password@localhost:5432/cloudtune"
    )

    # auto requires TLS for remote hosts; disable is only for trusted private
    # networks such as the PostgreSQL service inside this Compose project.
    database_ssl_mode: str = "auto"

    # JWT signing key must be generated locally and kept out of Git.
    # Use: python -c "import secrets; print(secrets.token_urlsafe(64))"
    jwt_secret_key: str = Field(min_length=64, repr=False)

    # Comma-separated list; set your real HTTPS app origin before deployment.
    cors_origins: str = "http://127.0.0.1:5500,http://localhost:5500"

    # CloudTune storage meter; tune to the provider plan in use.
    storage_quota_bytes: int = Field(default=1_000_000_000, ge=1_000_000)
    storage_upload_block_ratio: float = Field(default=0.95, gt=0.5, le=1.0)

    # Optional SMTP settings. Recovery remains unavailable until all required
    # values, including PUBLIC_APP_URL, are configured on the backend.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_from_email: str = ""
    smtp_starttls: bool = True
    smtp_use_ssl: bool = False
    public_app_url: str = ""

    # Supabase
    supabase_url: str
    supabase_key: str
    supabase_bucket: str = "music"

    @field_validator("database_ssl_mode")
    @classmethod
    def validate_database_ssl_mode(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"auto", "require", "disable"}:
            raise ValueError("DATABASE_SSL_MODE must be auto, require or disable")
        return normalized

    @field_validator("public_app_url")
    @classmethod
    def validate_public_app_url(
        cls,
        value: str,
        info: ValidationInfo,
    ) -> str:
        value = value.strip().rstrip("/")
        if not value:
            return ""
        parsed = urlsplit(value)
        local_hosts = {"localhost", "127.0.0.1"}
        environment = str(info.data.get("environment", "development")).strip().lower()
        development = environment in {"development", "dev", "local", "test"}
        is_local_http = (
            parsed.scheme == "http"
            and parsed.hostname in local_hosts
            and development
        )
        is_https = parsed.scheme == "https" and bool(parsed.hostname)
        if (
            not (is_https or is_local_http)
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "PUBLIC_APP_URL must use HTTPS; localhost HTTP is allowed only in development"
            )
        return value

    @model_validator(mode="after")
    def validate_smtp_transport(self):
        if self.smtp_starttls and self.smtp_use_ssl:
            raise ValueError("Choose SMTP_STARTTLS or SMTP_USE_SSL, not both")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
