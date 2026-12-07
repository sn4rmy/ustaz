from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str
    # HS256 needs a key of at least 32 bytes; PyJWT warns about shorter ones.
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    cors_origins: str = "http://localhost:5173"

    llm_provider: str = "gemini"
    teacher_model: str = "gemini-3.5-flash-lite"
    examiner_model: str = "gemini-3.5-flash-lite"
    mentor_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "gemini-embedding-2"
    # Only the keys of the selected provider are needed, so all are optional here.
    # Gemini also serves embeddings, so its key is needed with any real provider.
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    anthropic_api_key: str | None = None
    # Original files of uploaded materials, kept to re-embed them later.
    materials_dir: str = "data/materials"
    # BKT probability above which a topic counts as mastered.
    mastery_threshold: float = 0.95

    payment_provider: str = "mock"
    free_daily_message_limit: int = 20
    paddle_environment: Literal["sandbox", "production"] = "sandbox"
    # Needed only when payment_provider is "paddle", see docs/payments.md.
    paddle_client_token: str | None = None
    paddle_price_id: str | None = None
    paddle_webhook_secret: str | None = None

    # Requests per minute: sign-in per IP address, study requests per user.
    rate_limit_auth_per_minute: int = 10
    rate_limit_study_per_minute: int = 30

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]


settings = Settings()
