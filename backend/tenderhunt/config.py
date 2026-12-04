from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://tenderhunt:tenderhunt@localhost:5433/tenderhunt"
    cors_origins: list[str] = ["http://localhost:3000"]
    cors_origin_regex: str | None = r"http://(localhost|127\.0\.0\.1)(:\d+)?"

    # Which country's tenders to collect (as the sources name it).
    country: str = "Ethiopia"
    # How far back to look on each fetch, in days of publication.
    fetch_days: int = 60

    # Gemini judges candidate tenders against a profile. Free tier: tenders are public, but profile text is sent too.
    gemini_api_key: SecretStr | None = None
    gemini_models: list[str] = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    # Most candidates judged per profile per run, to stay inside the free tier.
    judge_limit: int = 40

    # Telegram bot (from @BotFather). The webhook secret proves updates come from Telegram.
    telegram_bot_token: SecretStr | None = None
    telegram_bot_username: str = "tenderhunt_et_bot"
    telegram_webhook_secret: SecretStr | None = None
    # Most alerts sent to one company per run; the rest are offered with /matches.
    alerts_per_run: int = 8

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        """Hosts give postgres:// or postgresql:// URLs; SQLAlchemy needs the driver named."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
