"""Application configuration settings for the SETUVYUHA API service."""

from functools import lru_cache
from typing import Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8081",
    "http://127.0.0.1:8081",
)
MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """Environment-driven application and database configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Validation errors reach startup logs, so never echo secrets or database URLs.
        hide_input_in_errors=True,
    )

    app_title: str = "SETUVYUHA API"
    app_description: str = "Backend API service for the SETUVYUHA platform."
    app_version: str = "0.1.0"
    service_name: str = "setuvyuha-api"
    app_env: str = "development"
    docs_url: str = "/docs"
    redoc_url: str = "/redoc"
    openapi_url: str = "/openapi.json"
    enable_api_docs: bool | None = None

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/setuvyuha"
    sql_echo: bool = False
    feed_stale_threshold_seconds: int = 60
    recovery_margin_floor_pct: float = 10.0
    auth_secret_key: str = ""
    auth_token_ttl_seconds: int = 43200
    operator_access_key: str = ""
    cors_origins: str = ""

    @field_validator("database_url")
    @classmethod
    def use_psycopg3_driver(cls, value: str) -> str:
        """Accept the driverless URLs that Render and other hosts provide."""
        cleaned = value.strip()
        for prefix in ("postgres://", "postgresql://"):
            if cleaned.startswith(prefix):
                return "postgresql+psycopg://" + cleaned[len(prefix):]
        return cleaned

    @property
    def is_production(self) -> bool:
        """Return True when running with production safeguards."""
        return self.app_env.strip().lower() in {"production", "prod"}

    @property
    def docs_enabled(self) -> bool:
        """Expose interactive docs outside production unless explicitly configured."""
        return not self.is_production if self.enable_api_docs is None else self.enable_api_docs

    @property
    def cors_origin_list(self) -> list[str]:
        """Return allowed browser origins, defaulting to local dev servers outside production."""
        configured = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        if configured or self.is_production:
            return configured
        return list(LOCAL_CORS_ORIGINS)

    @model_validator(mode="after")
    def require_production_safeguards(self) -> Self:
        """Refuse to start in production with missing or unsafe configuration."""
        if not self.is_production:
            return self
        problems: list[str] = []
        if len(self.auth_secret_key.strip()) < MIN_SECRET_LENGTH:
            problems.append(f"AUTH_SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters")
        if len(self.operator_access_key.strip()) < MIN_SECRET_LENGTH:
            problems.append(f"OPERATOR_ACCESS_KEY must be at least {MIN_SECRET_LENGTH} characters")
        if "database_url" not in self.model_fields_set:
            problems.append("DATABASE_URL must be set")
        elif self.database_url.startswith("sqlite") and (
            ":memory:" in self.database_url or self.database_url.endswith("://")
        ):
            problems.append("DATABASE_URL must not use an in-memory database")
        if "*" in self.cors_origins:
            problems.append("CORS_ORIGINS must list exact origins, not '*'")
        if self.sql_echo:
            problems.append("SQL_ECHO must be false because it logs query parameters")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems) + ".")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached instance of the application settings."""
    return Settings()
