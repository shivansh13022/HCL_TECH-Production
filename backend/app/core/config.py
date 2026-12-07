from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    secret_key: str = "dev-insecure-secret-key-change-in-env"
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    user_db_path: str = "./data/users.db"

    github_client_id: str = ""
    github_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    frontend_oauth_callback_url: str = "http://localhost:5173/oauth/callback"

    llm_provider: str = "openai_compatible"
    llm_api_key: str = ""
    llm_model: str = "your-text-model"
    vision_model: str = "your-vision-model"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    llm_base_url: str = "https://api.openai.com/v1"
    embedding_api_base: str = ""

    vector_db_path: str = "./data/indexes"
    repo_storage_path: str = "./data/repos"
    database_path: str = "./data/codesense.db"
    max_upload_mb: int = 50

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
