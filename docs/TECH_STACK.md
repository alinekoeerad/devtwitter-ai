<p align="center">
  <a href="TECH_STACK.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/TECH_STACK.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <strong>⚙️ Tech Stack</strong> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

# Tech Stack, Directory Structure & Engineering Standards

## 1. Approved Technology Stack

### Backend & Ingestion Worker (Python 3.11+; Docker/CI: 3.12)

| Layer | Technology | Role & Notes |
| :--- | :--- | :--- |
| **Web Framework** | FastAPI + Uvicorn | Async-first REST + SSE streaming backend |
| **Rate Limiting** | `slowapi` | Per-IP rate limiting on `/api/v1/chat*` (`CHAT_RATE_LIMIT`) |
| **LLM & Multimodal (Online)** | `google-genai` (`gemini-2.5-flash` primary + `gemini-3.5-flash-lite` fast routing) + OpenAI-compatible SDK (`openai`) | `gemini-3.5-flash-lite` with `404` fallback & `ThinkingConfig(thinking_budget=0)` on 2.5 JSON; supports Groq / OpenRouter `:free` & Groq Whisper (`whisper-large-v3-turbo`) |
| **Offline GPU Backfill (Optional)** | `faster-whisper` (`large-v3-turbo`) + `Qwen2.5-VL-7B-Instruct` (4-bit) + `ffmpeg` | Standalone Kaggle/Colab GPU worker (`scripts/offline_media_worker.py` & `notebooks/colab_offline_media_gpu.ipynb`) exchanging JSONL via `scripts/media_cache_io.py` |
| **Embeddings (Zero-Cost Local)** | `fastembed` (`intfloat/multilingual-e5-large`, 1024-dim) + `Qdrant/bm25` | Local CPU Dense (`passage_embed` / `query_embed`) + Sparse BM25 over Persian-normalized text (excluding contextual header) |
| **Reranking** | Jina (`jina-reranker-v2-base-multilingual`) / Cohere (`rerank-v3.5`) | Pinned cross-encoder versions with per-reranker thresholds (`JINA_MIN_SCORE`, `COHERE_MIN_SCORE`); LLM `can_answer: bool` fallback |
| **Vector Database** | Qdrant (`qdrant-client`) | `QDRANT_MODE=server` (`http://qdrant:6333`), collection `devtwitter_multilingual_e5_large`, deterministic `uuid5` point IDs |
| **Relational Cache** | SQLite + SQLAlchemy 2.0 + `aiosqlite` | `Posts` (`is_dirty`), `UrlCache`, `MediaCache`, `SyncState`, `ChatSession`, `ChatMessage`, `DailyQuota` |
| **Parsing & Scraping** | `httpx`, `trafilatura`, `PyMuPDF`, `youtube-transcript-api` | Async extraction with `follow_redirects=False` SSRF hop guard |
| **Telegram Bot** | `aiogram` v3.x | Live SSE streaming, `formatting.py` HTML & `<blockquote>` cards, `set_my_commands`, dynamic `/start`, multi-year `/year`, `/api` (transient BYOK + quota), `/model` (live Gemini selector), `/new`, `X-Bot-Secret` |
| **Testing & CI** | `pytest`, `pytest-asyncio`, GitHub Actions (`.github/workflows/ci.yml`) | **40 automated unit tests** (`persian`, `SSRF`, `chunking`, `media_cache_io`, `citation_stream`, `quota_and_byok`, `bot_formatting`) + Next.js build CI |

### Frontend Web Application (TypeScript)

| Layer | Technology | Role & Notes |
| :--- | :--- | :--- |
| **Framework** | Next.js 15.2 (`output: "standalone"`, App Router; local dev/Docker port `3010:3000`) + React 19 + TypeScript 5.7 | Strictly typed RTL web app (`UUIDv4` `session_id`, dynamic multi-year `FilterBar`, live `/api/v1/popular-questions`, BYOK `ApiSettingsModal`) |
| **Styling & Icons** | Tailwind CSS 3.4 + `lucide-react` 0.469 | Dark (`Logo Graphite`) & Light (`Warm Soft Paper`) themes + clean badges |
| **Markdown & Code** | `react-markdown` 9 + `remark-gfm` 4 + `rehype-highlight` 7 + `highlight.js` 11.10.0 | Per-block `dir="auto"`; **blocks arbitrary remote `<img>` tags** (allows only `https://media.dvtw.ir/`) |
| **Typography & Brand** | `Vazirmatn` + `JetBrains Mono` + `devtwitter-logo.jpg` / `devtwitter-logo-light.jpg` | Theme-matched Dark/Light logos, browser favicon, & dedicated `@DevTwitter` attribution |

> [!WARNING]
> **Concurrency & Storage Discipline:**
>
> - **Qdrant:** Use `QDRANT_MODE=server` from Phase 1 via `docker-compose.yml`. `QDRANT_MODE=local` holds a single-process file lock.
> - **SQLite WAL:** Initialize with `PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=5000;`, `PRAGMA foreign_keys=ON;`, and `PRAGMA synchronous=NORMAL;` on **local disk storage only** (never NFS/network filesystems). Keep ingestion write transactions short and batched.
> - **Telegram Bot:** Always call FastAPI over HTTP (`BACKEND_API_URL`) with `X-Bot-Secret`; never open local Qdrant/SQLite files directly.

---

## 2. Project Directory Structure

<details>
<summary><strong>Click to expand Full Repository Directory Tree</strong></summary>

```text
devtwitter-ai/
├── .github/workflows/
│   └── ci.yml                         # Automated pytest + Next.js build CI
├── AGENTS.md                          # Concise operational rules for AI coding agents
├── notebooks/
│   ├── colab_full_backfill.ipynb      # Zero-cost 6-year Colab T4 GPU backfill + Drive checkpoint
│   └── colab_offline_media_gpu.ipynb  # Colab/Kaggle T4 GPU notebook running offline_media_worker.py
├── docs/                              # Single source of truth project specifications
│   ├── PRD.md
│   ├── DATA_SCHEMA.md
│   ├── ARCHITECTURE.md
│   ├── TECH_STACK.md
│   ├── IMPLEMENTATION_PLAN.md
│   ├── fa/                            # Synchronized Persian documentation mirrors
│   ├── assets/
│   │   └── devtwitter-logo.jpg        # Official DevTwitter channel logo
│   └── archive/                       # Original .docx specification files
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI entrypoint, slowapi & lazy encoder warmup
│   │   ├── config.py                  # Pydantic Settings (.env loader)
│   │   ├── utils/
│   │   │   ├── persian.py             # Canonical Persian normalizer (ZWNJ -> space for BM25)
│   │   │   ├── security.py            # SSRF redirect-hop guard & safe archive checks
│   │   │   └── retry.py               # Exponential backoff + jitter for 429/5xx
│   │   ├── api/
│   │   │   ├── routes_chat.py         # /chat, /chat/stream (SSE), DELETE /sessions/{id}
│   │   │   ├── routes_posts.py        # /posts/{id}, /stats, /popular-questions
│   │   │   ├── routes_quota.py        # /quota and /models (dynamic Gemini discovery)
│   │   │   └── routes_admin.py        # /sync trigger
│   │   ├── db/
│   │   │   ├── sqlite.py              # SQLAlchemy models (WAL mode + DailyQuotaModel)
│   │   │   └── qdrant.py              # Qdrant hybrid collection, uuid5 IDs & stale delete
│   │   ├── ingestion/
│   │   │   ├── schemas.py             # EnrichedPost Pydantic v2 schema
│   │   │   ├── chunking.py            # Post-to-Chunk Hierarchy, deterministic uuid5 & contextual header
│   │   │   ├── github_sync.py         # Fetches JSON list & diffs new/edited messages
│   │   │   ├── text_parser.py         # Normalizes Telegram text & text_entities
│   │   │   ├── web_extractor.py       # Crawls URLs (follow_redirects=False), GitHub, YouTube
│   │   │   ├── media_extractor.py     # Smart-filtered Vision, Audio/Whisper, Video (ffmpeg), PDF, ZIP
│   │   │   └── pipeline.py            # Orchestrates web & media extractors and BM25 text refresh
│   │   ├── rag/
│   │   │   ├── llm_client.py          # Provider-agnostic LLM + BYOK ContextVar + 404 fallback
│   │   │   ├── query_analyzer.py      # Single-call intent routing, rewrite, filters & FA/EN
│   │   │   ├── retriever.py           # Concurrent E5+BM25 + RRF + Reranker + Gate before boost
│   │   │   └── generator.py           # Grounded prompt, streaming citation state machine & SSE
│   │   └── bot/
│   │       ├── bot.py                 # aiogram v3 runner + set_my_commands menu
│   │       ├── formatting.py          # Markdown -> Telegram HTML, <blockquote> tables & stats
│   │       └── handlers.py            # /start, /new, /year (multi), /stats, /help, /about, /sync, SSE stream
│   ├── tests/
│   │   ├── test_persian.py            # ZWNJ, digits & English identifier unit tests
│   │   ├── test_security.py           # SSRF redirect-hop & archive safety unit tests
│   │   ├── test_chunking.py           # is_dirty, uuid5 & stale cleanup unit tests
│   │   ├── test_media_cache_io.py     # Offline media manifest export & cache import tests
│   │   ├── test_citation_stream.py    # Streaming citation state machine unit tests
│   │   ├── test_quota_and_byok.py     # Daily quota, BYOK model validation & session delete tests
│   │   └── test_bot_formatting.py     # Telegram HTML, blockquote tables & popular questions tests
│   ├── eval/
│   │   ├── golden_dev.json            # Starter dev set (5 questions; target ~25) for threshold & prompt tuning
│   │   ├── golden_test.json           # Starter held-out test set (6 questions, ZWNJ & bilingual; target ~25-35)
│   │   └── run_eval.py                # Recall@5, MRR@5, Faithfulness & CI evaluator
│   ├── scripts/
│   │   ├── run_sync.py                # CLI sync, chunking, embedding & Qdrant upsert (--dry-run, --years, --tiers, --limit, --verify-query, --web-concurrency, --reindex)
│   │   ├── restore_from_colab.py      # Restores SQLite DB + Qdrant snapshot from Colab bundle
│   │   ├── media_cache_io.py          # --export-pending / --import-cache JSONL bridge
│   │   └── offline_media_worker.py    # Standalone Kaggle/Colab GPU media worker
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── public/images/ (devtwitter-logo.jpg, devtwitter-logo-light.jpg)
│   ├── src/
│   │   ├── app/ (layout.tsx, globals.css, page.tsx)
│   │   ├── components/ (ChatWindow, MessageBubble, FilterBar, FilterSidebar, PostInspectorDrawer, ApiSettingsModal, DevTwitterLogo; standalone/unused: ChannelAttributionCard, SourceCard)
│   │   └── lib/api.ts
│   ├── .env.local.example
│   ├── next.config.ts
│   ├── package.json
│   └── Dockerfile
├── .env.example
├── docker-compose.yml
├── README.md
└── README.fa.md
```

</details>

---

## 3. Environment Variables

| Variable | Default | Scope | Purpose |
| :--- | :--- | :--- | :--- |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-large` | Embeddings | Local CPU `fastembed` dense model (zero API cost) |
| `EMBEDDING_DIM` | `1024` | Embeddings | Output dimension for `intfloat/multilingual-e5-large` |
| `QDRANT_COLLECTION_NAME` | `devtwitter_multilingual_e5_large` | Database | Versioned Qdrant collection tied to embedding model |
| `LLM_PROVIDER` | `gemini` | LLM | `gemini` (`google-genai`) or `openai_compat` (Groq / OpenRouter `:free`) |
| `GEMINI_API_KEY` | — | LLM / Media | Google Gemini API key (default incremental multimodal & chat) |
| `OPENAI_COMPAT_BASE_URL` | — | LLM | Optional OpenAI-compatible base URL (e.g., Groq / OpenRouter) |
| `OPENAI_COMPAT_API_KEY` | — | LLM | Optional API key for OpenAI-compatible chat/query routing |
| `GROQ_API_KEY` | — | Audio | Optional Groq API key for free-tier Whisper (`whisper-large-v3-turbo`) |
| `SKIP_ANIMATIONS` | `true` | Media Filter | Skip GIFs (`animation`) and `sticker` from heavy processing |
| `IMAGE_OCR_MAX_CAPTION_CHARS` | `300` | Media Filter | Prioritize OCR on images with short captions |
| `SKIP_BANNER_IMAGES_WITH_LINKS` | `true` | Media Filter | Skip news banner images on posts that already carry external article links |
| `VIDEO_EXTRACT_MODE` | `audio_keyframes` | Media Filter | `audio_keyframes` (`ffmpeg` audio + 2–3 frames) or `raw_upload` |
| `JINA_MIN_SCORE` | `0.25` | RAG Gate | Abstention threshold for `jina-reranker-v2-base-multilingual` |
| `COHERE_MIN_SCORE` | `0.35` | RAG Gate | Abstention threshold for Cohere `rerank-v3.5` |
| `MAX_HISTORY_TURNS` | `8` | Session | Sliding window of server-side `ChatMessage` turns |
| `DEFAULT_DAILY_FREE_QUOTA` | `20` | Quota | Per-IP (Web) / per-chat (Telegram) daily free chat limit (bypassed by `X-Admin-Key` or transient BYOK `X-Gemini-Api-Key`) |
| `FAST_LLM_MODEL` | `gemini-3.5-flash-lite` | LLM | Fast JSON routing/reranking model (falls back to `PRIMARY_LLM_MODEL` on `404`) |
| `FASTEMBED_HOST_CACHE` | `./data/fastembed_cache` | Embeddings | Linux-compatible Docker bind mount for local ONNX cache (used in `docker-compose.yml`) |
| `FASTEMBED_CACHE_PATH` | `/app/fastembed_cache` | Embeddings | In-container fastembed ONNX cache path read by `qdrant.py` |
| `GITHUB_REPO` | `DevTwitter/devtwitter-data` | Ingestion | Source GitHub repository for yearly Telegram JSON exports |
| `SQLITE_BATCH_SIZE` | `50` | Database | Batch size for SQLite WAL ingestion commits |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Frontend | Backend FastAPI base URL baked into Next.js client bundle |
| `TELEGRAM_ADMIN_IDS` | — | Telegram | Comma-separated numeric Telegram user IDs allowed to run `/sync` |
| `ALLOWED_ORIGINS` | `http://localhost:3010,...` | Security | CORS allowed origins for FastAPI |
| `BOT_INTERNAL_SECRET` | `change_me_bot_secret` | Security | Shared `X-Bot-Secret` authorizing Telegram Bot `tg_<chat_id>` sessions |
| `CHAT_RATE_LIMIT` | `20/minute` | Security | `slowapi` per-IP limit on `/api/v1/chat*` |
| `MAX_DAILY_CHAT_COST_USD` | `5.0` | Cost Control | Daily API spend cap for live query/chat traffic |
| `MAX_DAILY_INGESTION_COST_USD` | `10.0` | Cost Control | Daily API spend cap for ongoing multimodal ingestion |

<details>
<summary><strong>Click to expand full .env.example</strong></summary>

```ini
# LLM & Multimodal Providers
LLM_PROVIDER=gemini                # "gemini" or "openai_compat"
GEMINI_API_KEY=your_gemini_api_key
PRIMARY_LLM_MODEL=gemini-2.5-flash
FAST_LLM_MODEL=gemini-3.5-flash-lite

# Optional OpenAI-Compatible Free-Tier Provider (Groq, OpenRouter :free)
OPENAI_COMPAT_BASE_URL=
OPENAI_COMPAT_API_KEY=
OPENAI_COMPAT_MODEL=

# Optional Groq Whisper for Ongoing Audio/Voice Transcription
GROQ_API_KEY=
GROQ_WHISPER_MODEL=whisper-large-v3-turbo

# Zero-Cost Local Embeddings (fastembed CPU)
EMBEDDING_MODEL=intfloat/multilingual-e5-large
EMBEDDING_DIM=1024

# Optional Pinned Rerankers (falls back to LLM binary can_answer if empty)
JINA_API_KEY=
JINA_RERANKER_MODEL=jina-reranker-v2-base-multilingual
JINA_MIN_SCORE=0.25

COHERE_API_KEY=
COHERE_RERANKER_MODEL=rerank-v3.5
COHERE_MIN_SCORE=0.35

# Optional GitHub Token (increases rate limit from 60 to 5000 req/hr)
GITHUB_TOKEN=

# Databases
SQLITE_DB_PATH=./data/devtwitter.db
QDRANT_MODE=server
QDRANT_PATH=./data/qdrant
QDRANT_URL=http://localhost:6333
QDRANT_COLLECTION_NAME=devtwitter_multilingual_e5_large

# Backend, Auth & Rate Limiting
BACKEND_API_URL=http://localhost:8000
ADMIN_API_KEY=change_me_secret_key
BOT_INTERNAL_SECRET=change_me_bot_secret
CHAT_RATE_LIMIT=20/minute
MAX_HISTORY_TURNS=8
DEFAULT_DAILY_FREE_QUOTA=20
ALLOWED_ORIGINS=http://localhost:3010,http://127.0.0.1:3010,http://localhost:3000

# Telegram Bot
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
ENABLE_TELEGRAM_BOT=true
TELEGRAM_ADMIN_IDS=
# Docker Compose override (host bind mount):
# FASTEMBED_HOST_CACHE=./data/fastembed_cache

# RAG Tuning
REACTION_BOOST_WEIGHT=0.05

# Smart Media Filtering & Cost Controls
MAX_CONCURRENT_EXTRACTIONS=5
WEB_FETCH_TIMEOUT_SECONDS=15
MAX_MEDIA_SIZE_MB=50
SKIP_ANIMATIONS=true
IMAGE_OCR_MAX_CAPTION_CHARS=300
SKIP_BANNER_IMAGES_WITH_LINKS=true
VIDEO_EXTRACT_MODE=audio_keyframes
MAX_DAILY_CHAT_COST_USD=5.0
MAX_DAILY_INGESTION_COST_USD=10.0

# Optional Observability (Langfuse)
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
```

</details>

---

## 4. Coding Rules for Engineering & AI Agents

1. **Strict Async I/O:** Use `httpx.AsyncClient`, `aiosqlite`, and async Qdrant client methods; never block the FastAPI event loop (run local `fastembed` CPU inference via `asyncio.to_thread` in async API routes).
2. **Cache First & Batched WAL Writes:** Check `UrlCache` / `MediaCache` by SHA-256 before external APIs; keep SQLite ingestion writes short and batched.
3. **E5 & BM25 Parity:** Use `fastembed` `passage_embed` at index time and `query_embed` at query time; pass BM25 text through `utils/persian.py` (ZWNJ -> space, preserving English identifiers) and exclude the contextual header from BM25.
4. **Deterministic Upsert:** Delete stale Qdrant points for `message_id` before upserting `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` points.
5. **Security & Cleanup:** Enforce `follow_redirects=False` SSRF redirect-hop validation (`http`/`https` only), Zip Bomb/Path Traversal checks, `react-markdown` remote `<img>` blocking, and immediate Gemini Files API upload deletion.
6. **Type Safety & Dynamic Discovery:** Strict Pydantic v2 + TypeScript interfaces; discover yearly JSON files from GitHub and UI/Bot year filters from `GET /api/v1/stats` dynamically (no hardcoded years).
7. **Clean Chat Responses:** Keep channel attribution in the dedicated Web UI card and Telegram `/start` / `/about`, never repeated as boilerplate in every reply.
