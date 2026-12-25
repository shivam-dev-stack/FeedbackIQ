from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _normalize_origin(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        return url.strip().rstrip("/").lower()
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


class Settings(BaseSettings):
    DATABASE_URL: str
    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SERVICE_ROLE_KEY: str

    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    DEBUG: bool = False
    SQL_ECHO: bool = False

    FRONTEND_URL: str = "http://localhost:3000"
    CORS_ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    COOKIE_SECURE: bool | None = None
    COOKIE_DOMAIN: str | None = None
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    ACCESS_TOKEN_COOKIE_NAME: str = "fiq_access_token"
    REFRESH_TOKEN_COOKIE_NAME: str = "fiq_refresh_token"
    # Scoped to the Next.js same-origin proxy auth prefix so refresh tokens are not sent on API data routes.
    # Set to "/auth" only if browsers call FastAPI directly without the /api proxy.
    REFRESH_TOKEN_COOKIE_PATH: str = "/api/auth"
    CSRF_COOKIE_NAME: str = "fiq_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    ACCESS_TOKEN_MAX_AGE_SECONDS: int = 3600
    REFRESH_TOKEN_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 30

    # Short-TTL auth verification caching & local JWKS verification
    AUTH_JWKS_ENABLED: bool = True
    AUTH_JWKS_CACHE_SECONDS: int = 300
    AUTH_USER_CACHE_TTL_SECONDS: int = 60
    AUTH_USER_CACHE_MAX_SIZE: int = 1024

    # Billing, plans & Razorpay integration (gracefully disabled until keys are configured)
    RAZORPAY_KEY_ID: str | None = None
    RAZORPAY_KEY_SECRET: str | None = None
    RAZORPAY_WEBHOOK_SECRET: str | None = None
    DEFAULT_BILLING_CURRENCY: Literal["INR", "USD"] = "INR"
    AI_CREDITS_PER_EXTERNAL_RECORD: int = 1

    STORAGE_BUCKET_IMPORTS: str = "feedback-imports"
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MiB
    MAX_IMPORT_ROWS: int = 10_000
    MAX_BATCH_FEEDBACK_ITEMS: int = 1_000

    # AI Intelligence Engine settings (external providers remain disabled per org until explicitly opted in)
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBEDDING_MODEL: str = "text-embedding-004"
    AI_PIPELINE_VERSION: str = "v1.0.0"
    AI_PROMPT_VERSION: str = "v1"
    LOCAL_EMBEDDING_DIMENSIONS: int = 64

    # Production hardening & observability
    LOG_LEVEL: str = "INFO"
    SENTRY_DSN: str | None = None
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH_REQUESTS: int = 20
    RATE_LIMIT_AUTH_WINDOW_SECONDS: int = 60
    RATE_LIMIT_ANALYSIS_REQUESTS: int = 10
    RATE_LIMIT_ANALYSIS_WINDOW_SECONDS: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                import json

                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ALLOWED_ORIGINS JSON value must be a list")
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if not self.REFRESH_TOKEN_COOKIE_PATH.startswith("/"):
            raise ValueError("REFRESH_TOKEN_COOKIE_PATH must start with '/'")

        if self.COOKIE_SAMESITE == "none" and not self.cookie_secure_effective:
            raise ValueError("COOKIE_SAMESITE='none' requires COOKIE_SECURE=True")

        if self.ENVIRONMENT == "production":
            if self.COOKIE_SECURE is False:
                raise ValueError("COOKIE_SECURE cannot be False when ENVIRONMENT='production'")
            if self.DEBUG:
                raise ValueError("DEBUG cannot be True when ENVIRONMENT='production'")
            if self.SQL_ECHO:
                raise ValueError("SQL_ECHO cannot be True when ENVIRONMENT='production'")
            if not self.FRONTEND_URL.lower().startswith("https://"):
                raise ValueError("FRONTEND_URL must use https:// when ENVIRONMENT='production'")
            for origin in self.CORS_ALLOWED_ORIGINS:
                if not origin.lower().startswith("https://"):
                    raise ValueError(
                        "All CORS_ALLOWED_ORIGINS must use https:// when ENVIRONMENT='production'"
                    )

        return self

    @property
    def cookie_secure_effective(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.ENVIRONMENT == "production"

    @property
    def allowed_request_origins(self) -> set[str]:
        origins = {_normalize_origin(origin) for origin in self.CORS_ALLOWED_ORIGINS if origin}
        if self.FRONTEND_URL:
            origins.add(_normalize_origin(self.FRONTEND_URL))
        return origins


settings = Settings()