"""FastAPI Core RAG Engine entrypoint."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.api import routes_admin, routes_chat, routes_posts, routes_quota
from app.config import get_settings
from app.db.qdrant import BM25Encoder, LocalDenseEncoder, QdrantStore
from app.db.sqlite import create_engine_and_session, init_db
from app.rag.generator import AnswerGenerator
from app.rag.llm_client import LLMClient
from app.rag.query_analyzer import QueryAnalyzer
from app.rag.retriever import HybridRetriever


logger = logging.getLogger(__name__)


async def _warmup_encoders(
    dense_encoder: LocalDenseEncoder, bm25_encoder: BM25Encoder
) -> None:
    """Warm up local fastembed models in background so FastAPI becomes healthy immediately."""
    try:
        logger.info("Starting background warmup for local fastembed encoders...")
        await asyncio.to_thread(dense_encoder._get_model)
        await asyncio.to_thread(bm25_encoder._get_model)
        logger.info("Local fastembed encoders warmed up and ready.")
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("Background encoder warmup failed (will retry on first query): %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize SQLite WAL, Qdrant Server, local fastembed models, and RAG components."""
    settings = get_settings()
    engine, session_maker = create_engine_and_session(settings.sqlite_db_path)
    await init_db(engine)

    qdrant = QdrantStore(settings)
    await qdrant.ensure_collection()

    dense_encoder = LocalDenseEncoder(model_name=settings.embedding_model)
    bm25_encoder = BM25Encoder()
    llm_client = LLMClient(settings)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_maker = session_maker
    app.state.qdrant = qdrant
    app.state.llm_client = llm_client
    app.state.query_analyzer = QueryAnalyzer(llm_client)
    app.state.retriever = HybridRetriever(settings, qdrant, dense_encoder, bm25_encoder, llm_client)
    app.state.generator = AnswerGenerator(llm_client)

    warmup_task = asyncio.create_task(_warmup_encoders(dense_encoder, bm25_encoder))

    try:
        yield
    finally:
        if not warmup_task.done():
            warmup_task.cancel()
            try:
                await warmup_task
            except asyncio.CancelledError:
                pass
        await qdrant.close()
        await engine.dispose()


app = FastAPI(
    title="DevTwitter RAG Knowledge Assistant API",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = routes_chat.limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

_origins_raw = (get_settings().allowed_origins or "*").strip()
_allowed_origins = (
    ["*"]
    if _origins_raw == "*"
    else [o.strip() for o in _origins_raw.split(",") if o.strip()]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_chat.router)
app.include_router(routes_posts.router)
app.include_router(routes_admin.router)
app.include_router(routes_quota.router)


@app.get("/health")
async def health_check() -> dict[str, Any]:
    """Liveness and readiness check for SQLite and Qdrant."""
    sqlite_ok = False
    qdrant_ok = False

    async with app.state.session_maker() as db:
        await db.execute(text("SELECT 1"))
        sqlite_ok = True

    qdrant_ok = await app.state.qdrant.client.collection_exists(
        app.state.settings.qdrant_collection_name
    )
    return {
        "status": "ok" if (sqlite_ok and qdrant_ok) else "degraded",
        "sqlite": sqlite_ok,
        "qdrant_collection": app.state.settings.qdrant_collection_name,
        "qdrant_ready": qdrant_ok,
    }
