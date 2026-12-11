"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Pydantic v2 settings for DevTwitter RAG."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM & Multimodal APIs
    gemini_api_key: str = ""
    primary_llm_model: str = "gemini-2.5-flash"
    fast_llm_model: str = "gemini-2.5-flash"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768

    # Optional Pinned Rerankers
    jina_api_key: str = ""
    jina_reranker_model: str = "jina-reranker-v2-base-multilingual"
    jina_min_score: float = 0.25

    cohere_api_key: str = ""
    cohere_reranker_model: str = "rerank-v3.5"
    cohere_min_score: float = 0.35

    # GitHub Source
    github_token: str = ""
    github_repo: str = "DevTwitter/devtwitter-data"

    # Databases
    sqlite_db_path: str = "./data/devtwitter.db"
    sqlite_batch_size: int = 50
    qdrant_mode: Literal["server", "local"] = "server"
    qdrant_path: str = "./data/qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection_name: str = "devtwitter_gemini_emb_001"

    # Backend, Auth & Rate Limiting
    backend_api_url: str = "http://localhost:8000"
    admin_api_key: str = "change_me_secret_key"
    bot_internal_secret: str = "change_me_bot_secret"
    chat_rate_limit: str = "20/minute"
    max_history_turns: int = 8

    # Telegram Bot
    telegram_bot_token: str = ""
    enable_telegram_bot: bool = True

    # RAG Tuning
    reaction_boost_weight: float = 0.05

    # Ingestion & Split Cost Controls
    max_concurrent_extractions: int = 5
    web_fetch_timeout_seconds: int = 15
    max_media_size_mb: int = 50
    max_daily_chat_cost_usd: float = 5.0
    max_daily_ingestion_cost_usd: float = 10.0

    # Optional Observability
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
