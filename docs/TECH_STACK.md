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
| **LLM & Multimodal** | `google-genai` (`gemini-2.5-flash` / `pro`) | Vision/Audio/Video extraction, query routing & synthesis; OpenAI-compatible fallback via `.env` |
| **Embeddings** | `gemini-embedding-001` + `fastembed` (`Qdrant/bm25`) | Multilingual Dense vectors + Sparse BM25 over Persian-normalized text |
| **Reranking** | Jina Reranker v2 / Cohere Rerank v3.5 | Multilingual cross-encoder reranking (LLM listwise fallback if keys omitted) |
| **Vector Database** | Qdrant (`qdrant-client`) | `QDRANT_MODE=server` (`http://qdrant:6333`) for Docker/multi-process |
| **Relational Cache** | SQLite + SQLAlchemy 2.0 + `aiosqlite` | `Posts`, `UrlCache`, `MediaCache`, `SyncState`, `ChatSession`, `ChatMessage` |
| **Parsing & Scraping** | `httpx`, `trafilatura`, `PyMuPDF`, `youtube-transcript-api` | Async web/article, PDF, and YouTube extraction |
| **Telegram Bot** | `aiogram` v3.x | Async bot calling FastAPI via HTTP (`BACKEND_API_URL`) |

### Frontend Web Application (TypeScript)

| Layer | Technology | Role & Notes |
| :--- | :--- | :--- |
| **Framework** | Next.js 15 (App Router) + React 19 + TypeScript | Strictly typed RTL web application |
| **Styling & Icons** | Tailwind CSS + `lucide-react` | Responsive layout & clean badges |
| **Markdown & Code** | `react-markdown` + `remark-gfm` + `rehype-highlight` | Per-block `dir="auto"` for mixed Persian prose & LTR code |
| **Typography & Brand** | `Vazirmatn` + `JetBrains Mono` + `devtwitter-logo.jpg` | Dedicated `@DevTwitter` attribution card in sidebar/footer |

> [!WARNING]
> **Concurrency & Locking Rules:**
> - **Qdrant:** Use `QDRANT_MODE=server` for Docker and all multi-process runs. `QDRANT_MODE=local` holds a single-process file lock.
> - **SQLite:** Initialize with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;`.
> - **Telegram Bot:** Always call FastAPI over HTTP (`BACKEND_API_URL`); never open local Qdrant/SQLite files directly from the bot process.

---

## 2. Project Directory Structure

<details>
<summary><strong>Click to expand Full Repository Directory Tree</strong></summary>

```text
devtwitter-ai/
├── docs/                              # Project specification documents
│   ├── PRD.md
│   ├── DATA_SCHEMA.md
│   ├── ARCHITECTURE.md
│   ├── TECH_STACK.md
│   ├── IMPLEMENTATION_PLAN.md
│   ├── fa/                            # Persian documentation mirrors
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
│   │   │   ├── sqlite.py              # SQLAlchemy models
│   │   │   └── qdrant.py              # Qdrant hybrid collection setup & search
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
| `RERANK_MIN_SCORE` | `0.25` | RAG Gate | Minimum reranker confidence before returning abstention |
| `REACTION_BOOST_WEIGHT` | `0.05` | Ranking | Lightweight tie-breaker boost from Telegram `reaction_score` |
| `MAX_MEDIA_SIZE_MB` | `50` | Ingestion | Maximum downloadable audio/video size per attachment |
| `MAX_DAILY_API_COST_USD` | `10.0` | Cost Control | Daily ingestion API spend safeguard |
| `BACKEND_API_URL` | `http://localhost:8000` | Bot / UI | FastAPI endpoint used by Telegram Bot & Frontend |

<details>
<summary><strong>Click to expand full .env.example</strong></summary>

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

</details>

---

## 4. Coding Rules for Engineering & AI Agents
1. **Strict Async I/O:** Use `httpx.AsyncClient`, `aiosqlite`, and async Qdrant client methods; never block the FastAPI event loop.
2. **Cache First:** Check `UrlCache` / `MediaCache` in SQLite by SHA-256 hash before calling external APIs.
3. **Persian Normalization Parity:** Pass text through `utils/persian.py` identically before BM25 indexing and BM25 querying.
4. **Graceful Degradation & Backoff:** Wrap extractors in `try/except` with exponential backoff + jitter on `429`/`5xx`, logging `status="failed"` without halting ingestion.
5. **Security & Cleanup:** Enforce SSRF IP guards, Zip Bomb/Path Traversal checks, and delete temporary Gemini Files API uploads immediately after extraction.
6. **Type Safety & Dynamic Discovery:** Strict Pydantic v2 + TypeScript interfaces; discover yearly JSON files dynamically from GitHub.
7. **Clean Chat Responses:** Keep channel attribution in the dedicated Web UI card and Telegram `/start` / `/about`, never repeated as boilerplate in every reply.
