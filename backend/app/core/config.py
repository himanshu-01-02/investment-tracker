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
    # Short-lived access token; clients silently refresh via the refresh cookie.
    jwt_access_token_expire_minutes: int = 15
    # Long-lived refresh token (rotated on every use, revocable server-side).
    refresh_token_expire_days: int = 30
    # Set to false on a shared / public instance to prevent open sign-ups.
    # The first registration is always allowed (used to bootstrap the admin).
    allow_registration: bool = True

    # ----- Refresh-token cookie attributes -----
    # Cookie name for the httpOnly refresh token.
    auth_cookie_name: str = "investtracker_refresh"
    # Set true in production (HTTPS). Required when samesite="none".
    auth_cookie_secure: bool = False
    # "lax" for same-site local dev; "none" for cross-site prod (Vercel <-> Fly).
    auth_cookie_samesite: str = "lax"
    # Optional explicit cookie domain (leave empty to scope to the API host).
    auth_cookie_domain: str | None = None

    # ----- Brute-force login lockout -----
    login_max_failed_attempts: int = 5
    login_lockout_minutes: int = 15

    # ----- Rate limiting (slowapi) -----
    rate_limit_enabled: bool = True
    # Applied to sensitive auth endpoints; format "<count>/<period>".
    auth_rate_limit: str = "10/minute"

    # ----- Google SSO (empty = Google sign-in disabled) -----
    google_client_id: str = ""

    # ----- First-run admin (optional; bootstrap runs only when BOTH are set) -----
    first_admin_email: str | None = None
    first_admin_password: str | None = None

    # ----- Providers (used in Phase 3; empty = feature disabled) -----
    goldapi_key: str = ""

    # ----- Scheduler (cron-based price/FX refresh) -----
    scheduler_enabled: bool = True
    # Intraday refresh (multiple times per day during market hours).
    # Set to False to revert to one-shot daily fetches only.
    prices_intraday_enabled: bool = True

    # ----- Staleness thresholds (used by /admin/refresh/auto) -----
    # When the last successful fetch is older than these limits, the
    # auto-refresh endpoint kicks off a background fetch on dashboard load.
    stale_fx_minutes: int = 90
    stale_equity_minutes: int = 60
    stale_gold_minutes: int = 90
    stale_amfi_hours: int = 26

    # ----- Advisor bot (LLM-powered) -----
    # Empty api_key disables the /advisor endpoints (503).
    advisor_llm_provider: str = "openai"  # openai | openai-compatible
    advisor_llm_base_url: str = "https://api.openai.com/v1"
    advisor_llm_api_key: str = ""
    advisor_llm_model: str = "gpt-4o-mini"
    advisor_llm_temperature: float = 0.2
    advisor_llm_max_tokens: int = 1500
    advisor_llm_timeout_seconds: float = 30.0
    # Per-user daily call quota (in-memory counter, resets at UTC midnight).
    advisor_daily_call_limit: int = 20

    # Market news / web search (used by market_movers + next_surge_ideas).
    # Empty key = those intents refuse gracefully instead of hallucinating.
    advisor_news_provider: str = "tavily"  # tavily | none
    advisor_news_api_key: str = ""
    advisor_news_max_results: int = 8
    advisor_news_max_age_hours: int = 48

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

    @field_validator("auth_cookie_samesite")
    @classmethod
    def _check_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"lax", "none", "strict"}:
            raise ValueError("AUTH_COOKIE_SAMESITE must be one of: lax, none, strict")
        return normalized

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
