"""Async SQLite persistence with WAL mode and short batched transaction discipline."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    event,
    select,
)
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for SQLite ORM models."""


class PostModel(Base):
    """Stores enriched Telegram posts, dirty flag, and extraction state."""

    __tablename__ = "posts"

    message_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    date_iso: Mapped[str] = mapped_column(String(64))
    date_unixtime: Mapped[int] = mapped_column(Integer, index=True)
    telegram_url: Mapped[str] = mapped_column(String(256))
    reply_to_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    child_reply_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    forwarded_from: Mapped[str | None] = mapped_column(String(256), nullable=True)
    hashtags: Mapped[list[str]] = mapped_column(JSON, default=list)
    external_urls: Mapped[list[str]] = mapped_column(JSON, default=list)
    content_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    reaction_score: Mapped[int] = mapped_column(Integer, default=0)

    clean_text: Mapped[str] = mapped_column(Text, default="")
    normalized_text: Mapped[str] = mapped_column(Text, default="")
    reply_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    correction_notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    media_extractions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    web_extractions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    poll_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    raw_hash: Mapped[str] = mapped_column(String(64), index=True)
    is_dirty: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    extraction_status: Mapped[str] = mapped_column(String(32), default="indexed")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class UrlCacheModel(Base):
    """Caches crawled external web pages by normalized URL SHA-256."""

    __tablename__ = "url_cache"

    url_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text, default="")
    extracted_markdown: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="ok")
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class MediaCacheModel(Base):
    """Caches multimodal Vision/Audio/Video/PDF extractions by media path/hash."""

    __tablename__ = "media_cache"

    media_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    media_path: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String(64))
    ocr_or_transcript: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="ok")
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SyncStateModel(Base):
    """Tracks GitHub yearly file SHAs and last synced message IDs."""

    __tablename__ = "sync_state"

    year_file: Mapped[str] = mapped_column(String(32), primary_key=True)
    github_sha: Mapped[str] = mapped_column(String(64), default="")
    last_message_id: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ChatSessionModel(Base):
    """Server-side session metadata (UUIDv4 for web, tg_<chat_id> for bot)."""

    __tablename__ = "chat_sessions"

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    channel: Mapped[str] = mapped_column(String(32), default="web")
    active_year_filter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ChatMessageModel(Base):
    """Server-side conversation turns storing sanitized assistant responses."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("chat_sessions.session_id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    cited_post_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DailyQuotaModel(Base):
    """Server-side per-IP daily free quota counter."""

    __tablename__ = "daily_quotas"

    quota_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


def create_engine_and_session(
    db_path: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an async SQLite engine configured for local-disk WAL mode."""
    path_obj = Path(db_path)
    path_obj.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite+aiosqlite:///{path_obj.as_posix()}"
    engine = create_async_engine(url, echo=False, future=True)

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn: Any, _connection_record: Any) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.close()

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    return engine, session_maker


async def init_db(engine: AsyncEngine) -> None:
    """Create all SQLite tables if they do not exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def load_posts_by_ids(
    session: AsyncSession, message_ids: list[int] | None = None
) -> dict[int, PostModel]:
    """Load existing posts keyed by message_id."""
    stmt = select(PostModel)
    if message_ids is not None:
        if not message_ids:
            return {}
        stmt = stmt.where(PostModel.message_id.in_(message_ids))
    result = await session.execute(stmt)
    return {row.message_id: row for row in result.scalars().all()}
