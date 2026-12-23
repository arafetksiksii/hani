from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting comes from the environment (or a local .env), never from code."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    environment: str = "development"
    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    # Any OIDC provider (Clerk, Supabase, Auth0, Google): its issuer, our audience, its public keys.
    auth_issuer: str | None = None
    auth_audience: str | None = None
    auth_jwks_url: str | None = None
    sentry_dsn: str | None = None
    ops_token: str | None = None
    # Browser origins allowed to call the API, comma-separated (the web app's URLs).
    allowed_origins: str = "http://localhost:3000"

    @property
    def web_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @field_validator("database_url")
    @classmethod
    def use_asyncpg(cls, url: str) -> str:
        # Neon hands out libpq URLs; asyncpg needs its own scheme and takes `ssl`, not `sslmode`.
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query))
        sslmode = query.pop("sslmode", None)
        query.pop("channel_binding", None)
        if sslmode and sslmode != "disable":
            query["ssl"] = "require"
        scheme = "postgresql+asyncpg"
        return urlunsplit(
            (scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values are read from the environment
