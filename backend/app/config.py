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

    # LLM & Multimodal Providers
    llm_provider: Literal["gemini", "openai_compat"] = "gemini"
    gemini_api_key: str = ""
    primary_llm_model: str = "gemini-2.5-flash"
    fast_llm_model: str = "gemini-3.5-flash-lite"

    # Optional OpenAI-Compatible Free-Tier Provider (Groq, OpenRouter :free)
    openai_compat_base_url: str = ""
    openai_compat_api_key: str = ""
    openai_compat_model: str = ""

    # Optional Groq Whisper for Ongoing Audio/Voice Transcription
    groq_api_key: str = ""
    groq_whisper_model: str = "whisper-large-v3-turbo"

    # Zero-Cost Local Embeddings (fastembed CPU)
    embedding_model: str = "intfloat/multilingual-e5-large"
    embedding_dim: int = 1024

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
    qdrant_collection_name: str = "devtwitter_multilingual_e5_large"

    # Backend, Auth & Rate Limiting
    backend_api_url: str = "http://localhost:8000"
    admin_api_key: str = "change_me_secret_key"
    bot_internal_secret: str = "change_me_bot_secret"
    chat_rate_limit: str = "20/minute"
    max_history_turns: int = 8
    default_daily_free_quota: int = 20
    allowed_origins: str = "http://localhost:3010,http://127.0.0.1:3010,http://localhost:3000"

    # Telegram Bot
    telegram_bot_token: str = ""
    enable_telegram_bot: bool = True
    telegram_admin_ids: str = ""

    # RAG Tuning
    reaction_boost_weight: float = 0.05

    # Smart Media Filtering & Cost Controls
    max_concurrent_extractions: int = 5
    web_fetch_timeout_seconds: int = 15
    max_media_size_mb: int = 50
    skip_animations: bool = True
    image_ocr_max_caption_chars: int = 300
    skip_banner_images_with_links: bool = True
    video_extract_mode: Literal["audio_keyframes", "raw_upload"] = "audio_keyframes"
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
