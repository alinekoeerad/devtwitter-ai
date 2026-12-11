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

### Backend & Ingestion Worker (Python 3.11+)

| Layer | Technology | Role & Notes |
| :--- | :--- | :--- |
| **Web Framework** | FastAPI + Uvicorn | Async-first REST + SSE streaming backend |
| **Rate Limiting** | `slowapi` | Per-IP / per-session rate limiting on `/api/v1/chat*` (`CHAT_RATE_LIMIT`) |
| **LLM & Multimodal** | `google-genai` (`gemini-2.5-flash` / `pro`) | Vision/Audio/Video extraction, single-call intent/query routing & synthesis; OpenAI-compatible fallback via `.env` |
| **Embeddings** | `gemini-embedding-001` + `fastembed` (`Qdrant/bm25`) | Multilingual Dense vectors + Sparse BM25 over Persian-normalized text (excluding contextual header) |
| **Reranking** | Jina (`jina-reranker-v2-base-multilingual`) / Cohere (`rerank-v3.5`) | Pinned cross-encoder versions with per-reranker thresholds (`JINA_MIN_SCORE`, `COHERE_MIN_SCORE`); LLM `can_answer: bool` fallback |
| **Vector Database** | Qdrant (`qdrant-client`) | `QDRANT_MODE=server` (`http://qdrant:6333`), collection `devtwitter_gemini_emb_001`, deterministic `uuid5` point IDs |
| **Relational Cache** | SQLite + SQLAlchemy 2.0 + `aiosqlite` | `Posts` (`is_dirty`), `UrlCache`, `MediaCache`, `SyncState`, `ChatSession`, `ChatMessage` |
| **Parsing & Scraping** | `httpx`, `trafilatura`, `PyMuPDF`, `youtube-transcript-api` | Async extraction with `follow_redirects=False` SSRF hop guard |
| **Telegram Bot** | `aiogram` v3.x | Async bot calling FastAPI via HTTP (`BACKEND_API_URL`) with `X-Bot-Secret` |
| **Testing & Eval** | `pytest`, `pytest-asyncio` | Automated unit tests for normalizer, SSRF guard, dirty-flag chunking & streaming citation state machine |

### Frontend Web Application (TypeScript)

| Layer | Technology | Role & Notes |
| :--- | :--- | :--- |
| **Framework** | Next.js 15 (App Router) + React 19 + TypeScript | Strictly typed RTL web application (`UUIDv4` `session_id`, dynamic stats filters) |
| **Styling & Icons** | Tailwind CSS + `lucide-react` | Responsive layout & clean badges |
| **Markdown & Code** | `react-markdown` + `remark-gfm` + `rehype-highlight` | Per-block `dir="auto"`; **blocks arbitrary remote `<img>` tags** (allows only `https://media.dvtw.ir/` or disables remote images) |
| **Typography & Brand** | `Vazirmatn` + `JetBrains Mono` + `devtwitter-logo.jpg` | Dedicated `@DevTwitter` attribution card in sidebar/footer |

> [!WARNING]
> **Concurrency & Storage Discipline:**
> - **Qdrant:** Use `QDRANT_MODE=server` from Phase 1 via `docker-compose.yml`. `QDRANT_MODE=local` holds a single-process file lock.
> - **SQLite WAL:** Initialize with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` on **local disk storage only** (never NFS/network filesystems). Keep ingestion write transactions short and batched.
> - **Telegram Bot:** Always call FastAPI over HTTP (`BACKEND_API_URL`) with `X-Bot-Secret`; never open local Qdrant/SQLite files directly.

---

## 2. Project Directory Structure

<details>
<summary><strong>Click to expand Full Repository Directory Tree</strong></summary>

```text
devtwitter-ai/
├── AGENTS.md                          # Concise operational rules for AI coding agents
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
│   │   ├── main.py                    # FastAPI entrypoint + slowapi middleware
│   │   ├── config.py                  # Pydantic Settings (.env loader)
│   │   ├── utils/
│   │   │   ├── persian.py             # Canonical Persian normalizer (ZWNJ -> space for BM25)
│   │   │   ├── security.py            # SSRF redirect-hop guard & safe archive checks
│   │   │   └── retry.py               # Exponential backoff + jitter for 429/5xx
│   │   ├── api/
│   │   │   ├── routes_chat.py         # /chat and /chat/stream (SSE, server-side history)
│   │   │   ├── routes_posts.py        # /posts/{id} and /stats
│   │   │   └── routes_admin.py        # /sync trigger
│   │   ├── db/
│   │   │   ├── sqlite.py              # SQLAlchemy models (WAL mode)
│   │   │   └── qdrant.py              # Qdrant hybrid collection, uuid5 IDs & stale delete
│   │   ├── ingestion/
│   │   │   ├── github_sync.py         # Fetches JSON list & diffs new/edited messages
│   │   │   ├── text_parser.py         # Normalizes Telegram text & text_entities
│   │   │   ├── web_extractor.py       # Crawls URLs (follow_redirects=False), GitHub, YouTube
│   │   │   ├── media_extractor.py     # Multimodal Vision, Audio, Video, PDF, Archive handlers
│   │   │   └── pipeline.py            # Orchestrates extraction -> SQLite -> Chunking -> Qdrant
│   │   ├── rag/
│   │   │   ├── query_analyzer.py      # Single-call intent routing, rewrite, filters & FA/EN
│   │   │   ├── retriever.py           # Hybrid RRF + Pinned Reranker + Gate before log1p boost
│   │   │   └── generator.py           # Grounded prompt, streaming citation state machine & SSE
│   │   └── bot/
│   │       ├── bot.py                 # aiogram v3 Telegram bot runner
│   │       └── handlers.py            # /start, /about, /year, Q&A (X-Bot-Secret), inline buttons
│   ├── tests/
│   │   ├── test_persian.py            # ZWNJ, digits & English identifier unit tests
│   │   ├── test_security.py           # SSRF redirect-hop & archive safety unit tests
│   │   ├── test_chunking.py           # is_dirty, uuid5 & stale cleanup unit tests
│   │   └── test_citation_stream.py    # Streaming citation state machine unit tests
│   ├── eval/
│   │   ├── golden_dev.json            # ~25 dev questions for threshold & prompt tuning
│   │   ├── golden_test.json           # ~25-35 held-out questions (ZWNJ & bilingual pairs)
│   │   └── run_eval.py                # Recall@5, MRR@5, Faithfulness & CI evaluator
│   ├── scripts/
│   │   └── run_sync.py                # CLI sync (--dry-run inventory, --tiers support)
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── public/images/devtwitter-logo.jpg
│   ├── src/
│   │   ├── app/ (layout.tsx, page.tsx)
│   │   ├── components/ (ChatWindow, MessageBubble, SourceCard, FilterSidebar, ChannelAttributionCard)
│   │   └── lib/api.ts
│   ├── package.json
│   └── Dockerfile
├── .env.example
├── docker-compose.yml
└── README.md
```

</details>

---

## 3. Environment Variables

| Variable | Default | Scope | Purpose |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | — | Required | Google Gemini API key for LLM, Vision, Audio, Video & Embeddings |
| `QDRANT_MODE` | `server` | Database | `server` (Docker/multi-process) or `local` (single-process dev only) |
| `QDRANT_COLLECTION_NAME` | `devtwitter_gemini_emb_001` | Database | Versioned Qdrant collection name tied to embedding model |
| `JINA_MIN_SCORE` | `0.25` | RAG Gate | Abstention threshold for `jina-reranker-v2-base-multilingual` |
| `COHERE_MIN_SCORE` | `0.35` | RAG Gate | Abstention threshold for Cohere `rerank-v3.5` |
| `REACTION_BOOST_WEIGHT` | `0.05` | Ranking | Tie-breaker weight for `log1p`/percentile `reaction_score` (applied after gate) |
| `MAX_HISTORY_TURNS` | `8` | Session | Sliding window of server-side `ChatMessage` turns loaded per request |
| `BOT_INTERNAL_SECRET` | `change_me_bot_secret` | Security | Shared `X-Bot-Secret` header authorizing Telegram Bot `tg_<chat_id>` sessions |
| `CHAT_RATE_LIMIT` | `20/minute` | Security | `slowapi` per-IP/session limit on `/api/v1/chat*` |
| `MAX_DAILY_CHAT_COST_USD` | `5.0` | Cost Control | Daily API spend cap for live query/chat traffic |
| `MAX_DAILY_INGESTION_COST_USD` | `10.0` | Cost Control | Daily API spend cap for background ingestion & multimodal extraction |
| `MAX_MEDIA_SIZE_MB` | `50` | Ingestion | Maximum downloadable audio/video size per attachment |
| `BACKEND_API_URL` | `http://localhost:8000` | Bot / UI | FastAPI endpoint used by Telegram Bot & Frontend |

<details>
<summary><strong>Click to expand full .env.example</strong></summary>

```ini
# LLM & Multimodal APIs
GEMINI_API_KEY=your_gemini_api_key
PRIMARY_LLM_MODEL=gemini-2.5-flash
FAST_LLM_MODEL=gemini-2.5-flash
EMBEDDING_MODEL=gemini-embedding-001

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
QDRANT_COLLECTION_NAME=devtwitter_gemini_emb_001

# Backend, Auth & Rate Limiting
BACKEND_API_URL=http://localhost:8000
ADMIN_API_KEY=change_me_secret_key
BOT_INTERNAL_SECRET=change_me_bot_secret
CHAT_RATE_LIMIT=20/minute
MAX_HISTORY_TURNS=8

# Telegram Bot
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
ENABLE_TELEGRAM_BOT=true

# RAG Tuning
REACTION_BOOST_WEIGHT=0.05

# Ingestion & Split Cost Controls
MAX_CONCURRENT_EXTRACTIONS=5
WEB_FETCH_TIMEOUT_SECONDS=15
MAX_MEDIA_SIZE_MB=50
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
1. **Strict Async I/O:** Use `httpx.AsyncClient`, `aiosqlite`, and async Qdrant client methods; never block the FastAPI event loop.
2. **Cache First & Batched WAL Writes:** Check `UrlCache` / `MediaCache` by SHA-256 before external APIs; keep SQLite ingestion writes short and batched.
3. **Persian & BM25 Parity:** Pass text through `utils/persian.py` (ZWNJ -> space for BM25, preserving English identifiers) identically at index and query time, and exclude the contextual header from BM25 input.
4. **Deterministic Upsert:** Delete stale Qdrant points for `message_id` before upserting `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` points.
5. **Security & Cleanup:** Enforce `follow_redirects=False` SSRF redirect-hop validation (`http`/`https` only), Zip Bomb/Path Traversal checks, `react-markdown` remote `<img>` blocking, and immediate Gemini Files API upload deletion.
6. **Type Safety & Dynamic Discovery:** Strict Pydantic v2 + TypeScript interfaces; discover yearly JSON files and UI year filters dynamically (no hardcoded `2020–2026+`).
7. **Clean Chat Responses:** Keep channel attribution in the dedicated Web UI card and Telegram `/start` / `/about`, never repeated as boilerplate in every reply.
