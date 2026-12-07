from functools import lru_cache
from pathlib import Path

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
    vision_model: str = "embeddinggemma-2"
    embedding_model: str = "embeddinggemma-2"
    embedding_dim: int = 768
    ollama_base_url: str = "http://localhost:11434"
    ollama_request_timeout: float = 30.0
    embedding_batch_size: int = 32
    vision_enabled: bool = True
    max_indexed_file_mb: int = 5

    llm_base_url: str = "https://api.openai.com/v1"
    embedding_api_base: str = ""

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_local_path: str = "./data/qdrant_local"
    qdrant_collection_prefix: str = "codesense"
    qdrant_bm25_model: str = "qdrant/bm25"

    vector_db_path: str = "./data/indexes"
    repo_storage_path: str = "./data"
    database_path: str = "./data/codesense.db"
    max_upload_mb: int = 50

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_indexed_file_bytes(self) -> int:
        return self.max_indexed_file_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


def repo_dir(repo_id: str) -> Path:
    """Return the artifact directory for a repository: ./data/{repo_id}/."""
    return Path(get_settings().repo_storage_path) / repo_id


def raw_dir(repo_id: str) -> Path:
    return repo_dir(repo_id) / "raw"


def graph_path(repo_id: str) -> Path:
    return repo_dir(repo_id) / "graph.json"


def kuzu_path(repo_id: str) -> Path:
    return repo_dir(repo_id) / "graph.kuzu"


def chunks_path(repo_id: str) -> Path:
    return repo_dir(repo_id) / "chunks.jsonl"


def manifest_path(repo_id: str) -> Path:
    return repo_dir(repo_id) / "manifest.json"


def qdrant_collection_name(repo_id: str) -> str:
    return f"{get_settings().qdrant_collection_prefix}_{repo_id}"
