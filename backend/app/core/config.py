from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Secrets and identity-bearing values have NO defaults — the app fails to
    start if they are missing. This is intentional: a hardcoded fallback secret
    must never be committed to the repo or end up in a deployment.

    A ``.env`` file in the working directory is read for local development; in
    Docker the values come from compose's ``env_file`` directive.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ----- Postgres (required, no defaults) -----
    postgres_user: str = Field(min_length=1)
    postgres_password: str = Field(min_length=1)
    postgres_db: str = Field(min_length=1)

    # ----- Postgres (optional, non-secret) -----
    postgres_host: str = "db"
    postgres_port: int = 5432
    # SSL mode for Postgres. Set to "require" for Neon/managed providers.
    # Leave empty for plain TCP (local docker compose).
    postgres_sslmode: str = ""

    # ----- Backend -----
    backend_cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    log_level: str = "INFO"

    # ----- Auth (JWT secret required, others have safe non-secret defaults) -----
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24 * 7  # 7 days
    # Set to false on a shared / public instance to prevent open sign-ups.
    # The first registration is always allowed (used to bootstrap the admin).
    allow_registration: bool = True

    # ----- First-run admin (optional; bootstrap runs only when BOTH are set) -----
    first_admin_email: str | None = None
    first_admin_password: str | None = None

    # ----- Providers (used in Phase 3; empty = feature disabled) -----
    goldapi_key: str = ""

    # ----- Scheduler (cron-based daily price/FX refresh) -----
    scheduler_enabled: bool = True

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def _split_cors(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("first_admin_password")
    @classmethod
    def _check_admin_password(cls, value: str | None) -> str | None:
        if value is not None and len(value) < 8:
            raise ValueError("FIRST_ADMIN_PASSWORD must be at least 8 characters")
        return value

    @property
    def database_url(self) -> str:
        # URL-encode user/password/db so values containing reserved characters
        # like '@', ':', '/', '#' don't corrupt the DSN parser.
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        db = quote_plus(self.postgres_db)
        url = (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{db}"
        )
        if self.postgres_sslmode:
            url += f"?sslmode={self.postgres_sslmode}"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
