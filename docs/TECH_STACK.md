<p align="center">
  <a href="TECH_STACK.md"><img src="https://img.shields.io/badge/English-Active-2563eb?style=for-the-badge" alt="English" /></a>
  <a href="fa/TECH_STACK.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

# Tech Stack, Directory Structure & Engineering Standards

## 1. Approved Technology Stack

### Backend & Ingestion Worker (Python 3.11+)
- **Web Framework:** FastAPI + Uvicorn (async-first).
- **LLM & Multimodal SDK:** `google-genai` (primary, using `gemini-2.5-flash` for multimodal vision/audio/video/extraction & query routing, and `gemini-2.5-pro` or `gemini-2.5-flash` for answer synthesis) with an abstraction layer supporting OpenAI-compatible APIs via `.env`.
- **Embeddings:** `gemini-embedding-001` (Dense) + `fastembed` (`Qdrant/bm25` for Sparse vectors over Persian-normalized text).
- **Reranking:** Jina Reranker API (`jina-reranker-v2-base-multilingual`) or Cohere Rerank API (configurable; fallback to LLM listwise reranker if API key is omitted).
- **Vector Database:** Qdrant (`qdrant-client`).
  - **Concurrency Rule:** Use `QDRANT_MODE=server` (`http://qdrant:6333`) for Docker and all multi-process deployments. `QDRANT_MODE=local` (`./data/qdrant`) uses a single-process file lock and is strictly restricted to single-process local development.
- **Relational Cache & State DB:** SQLite with SQLAlchemy 2.0 (async) + `aiosqlite`, initialized with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` for concurrent read/write safety.
- **Web & Document Parsing:** `httpx` (async HTTP), `trafilatura` (web article extraction), `PyMuPDF` (`fitz` for PDFs), `youtube-transcript-api`.
- **Telegram Bot:** `aiogram` v3.x (async), communicating with the FastAPI backend via HTTP (`BACKEND_API_URL`) rather than opening local DB/Qdrant files directly.

### Frontend Web Application (TypeScript)
- **Framework:** Next.js 15 (App Router) + React 19 + TypeScript.
- **Styling & UI:** Tailwind CSS + `lucide-react` icons.
- **Markdown & Code Rendering:** `react-markdown` + `remark-gfm` + `rehype-highlight` (with `dir="auto"` per block so mixed Persian prose and LTR code blocks render cleanly).
- **Fonts:** `Vazirmatn` (Google Fonts) for Persian UI + `JetBrains Mono` for code blocks.
- **Channel Branding:** Displays the official DevTwitter logo (`frontend/public/images/devtwitter-logo.jpg`) in a dedicated attribution/about card linking to `https://t.me/DevTwitter` and `https://github.com/DevTwitter/devtwitter-data`.

---

## 2. Project Directory Structure

```text
devtwitter-ai/
├── docs/                              # Project specification documents
│   ├── PRD.md
│   ├── DATA_SCHEMA.md
│   ├── ARCHITECTURE.md
│   ├── TECH_STACK.md
│   ├── IMPLEMENTATION_PLAN.md
│   ├── assets/
│   │   └── devtwitter-logo.jpg        # Official DevTwitter channel logo
│   └── archive/                       # Original .docx specification files
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI entrypoint
│   │   ├── config.py                  # Pydantic Settings (.env loader)
│   │   ├── utils/
│   │   │   ├── persian.py             # Deterministic Persian normalizer
│   │   │   ├── security.py            # SSRF IP guard & safe archive checks
│   │   │   └── retry.py               # Exponential backoff + jitter for 429/5xx
│   │   ├── api/
│   │   │   ├── routes_chat.py         # /chat and /chat/stream (SSE)
│   │   │   ├── routes_posts.py        # /posts/{id} and /stats
│   │   │   └── routes_admin.py        # /sync trigger
│   │   ├── db/
│   │   │   ├── sqlite.py              # SQLAlchemy models (Posts, UrlCache, MediaCache, SyncState, ChatSession, ChatMessage)
│   │   │   └── qdrant.py              # Qdrant hybrid collection setup & search queries
│   │   ├── ingestion/
│   │   │   ├── github_sync.py         # Fetches JSON list & diffs new/edited messages
│   │   │   ├── text_parser.py         # Normalizes Telegram text & text_entities
│   │   │   ├── web_extractor.py       # Crawls URLs, GitHub READMEs, YouTube transcripts
│   │   │   ├── media_extractor.py     # Multimodal Vision, Audio, Video, PDF, Archive handlers
│   │   │   └── pipeline.py            # Orchestrates extraction -> SQLite -> Chunking -> Qdrant
│   │   ├── rag/
│   │   │   ├── query_analyzer.py      # Contextualization, temporal filters & bilingual expansion
│   │   │   ├── retriever.py           # Hybrid RRF search + Reranker + reaction boost + abstention
│   │   │   └── generator.py           # Grounded prompt, citation verifier & streaming builder
│   │   └── bot/
│   │       ├── bot.py                 # aiogram v3 Telegram bot runner
│   │       └── handlers.py            # /start, /about, /year, message Q&A, inline citations
│   ├── eval/
│   │   ├── golden_dataset.json        # Curated 30-50 question benchmark
│   │   └── run_eval.py                # Retrieval & citation accuracy evaluator
│   ├── scripts/
│   │   └── run_sync.py                # CLI script for manual/cron ingestion (--dry-run support)
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── public/
│   │   └── images/
│   │       └── devtwitter-logo.jpg
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx             # RTL layout + Vazirmatn font
│   │   │   └── page.tsx               # Main chat interface
│   │   ├── components/
│   │   │   ├── ChatWindow.tsx
│   │   │   ├── MessageBubble.tsx      # Markdown + bidirectional RTL/LTR code rendering
│   │   │   ├── SourceCard.tsx         # Telegram post & external URL citation cards
│   │   │   ├── FilterSidebar.tsx      # Year & content-type filters
│   │   │   └── ChannelAttributionCard.tsx # Dedicated @DevTwitter logo & attribution
│   │   └── lib/
│   │       └── api.ts                 # SSE stream consumer & typed API client
│   ├── package.json
│   └── Dockerfile
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## 3. Environment Variables (`.env.example`)

```ini
# LLM & Multimodal APIs
GEMINI_API_KEY=your_gemini_api_key
PRIMARY_LLM_MODEL=gemini-2.5-flash
FAST_LLM_MODEL=gemini-2.5-flash
EMBEDDING_MODEL=gemini-embedding-001

# Optional Reranker (falls back to LLM reranking if empty)
JINA_API_KEY=
COHERE_API_KEY=

# Optional GitHub Token (increases rate limit from 60 to 5000 req/hr)
GITHUB_TOKEN=

# Databases
SQLITE_DB_PATH=./data/devtwitter.db
QDRANT_MODE=server                 # "server" (required for Docker/multi-process) or "local" (single-process dev only)
QDRANT_PATH=./data/qdrant
QDRANT_URL=http://localhost:6333

# Backend & Telegram Bot
BACKEND_API_URL=http://localhost:8000
ADMIN_API_KEY=change_me_secret_key
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
ENABLE_TELEGRAM_BOT=true

# RAG Tuning & Guardrails
RERANK_MIN_SCORE=0.25
REACTION_BOOST_WEIGHT=0.05

# Ingestion & Cost Controls
MAX_CONCURRENT_EXTRACTIONS=5
WEB_FETCH_TIMEOUT_SECONDS=15
MAX_MEDIA_SIZE_MB=50
MAX_DAILY_API_COST_USD=10.0

# Optional Observability (Langfuse)
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
```

---

## 4. Coding Rules for Engineering & AI Agents
1. **Strict Async I/O:** Use `httpx.AsyncClient`, `aiosqlite`, and async Qdrant client methods throughout the backend. Never block the FastAPI event loop with synchronous requests or `time.sleep`.
2. **Cache Before Calling External APIs:** Every URL fetch and media extraction MUST check `UrlCache` / `MediaCache` in SQLite by SHA-256 hash first.
3. **Persian Normalization Parity:** Always pass text through `utils/persian.py` before both BM25 indexing and BM25 querying.
4. **Graceful Degradation & Backoff:** Wrap individual extractors (web scraper, vision, audio, PDF) in structured `try/except` blocks with exponential backoff + jitter on `429`/`5xx`, recording `status="failed"` + `error_reason` in SQLite while allowing the rest of the message to be indexed.
5. **Security & Media Cleanup:** Validate external URLs against SSRF private/loopback IP ranges before fetching; enforce Zip Bomb / Path Traversal checks on archives; delete temporary Gemini Files API uploads after extraction completes.
6. **Type Safety:** Use strict Pydantic v2 models for all API payloads, configuration, and internal DTOs, and strict TypeScript interfaces on the frontend.
7. **No Hardcoded Secrets or Years:** Discover available yearly JSON files dynamically from the GitHub repository rather than hardcoding year lists.
8. **Clean Chat Responses:** Do not inject repetitive channel-attribution boilerplate into every chat answer; keep channel attribution in the dedicated Web UI card and Telegram `/start` / `/about` commands.
