<p align="center">
  <a href="../TECH_STACK.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="TECH_STACK.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-2563eb?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<div dir="rtl">

# پشتهٔ فناوری، ساختار پوشه‌ها و استانداردهای مهندسی

## ۱. پشتهٔ فناوری مصوب (Approved Tech Stack)

### Backend و Ingestion Worker (Python 3.11+)
- **Web Framework:** فریم‌ورک FastAPI + Uvicorn (به صورت async-first).
- **LLM & Multimodal SDK:** کتابخانهٔ `google-genai` (اصلی، با مدل `gemini-2.5-flash` برای Vision/Audio/Video/Extraction و Query Routing، و `gemini-2.5-pro` یا `gemini-2.5-flash` برای تولید پاسخ) همراه با لایهٔ انتزاعی برای پشتیبانی از APIهای سازگار با OpenAI از طریق `.env`.
- **Embeddings:** مدل `gemini-embedding-001` (برای Dense) + کتابخانهٔ `fastembed` (`Qdrant/bm25` برای بردارهای Sparse روی متن نرمال‌سازی‌شدهٔ فارسی).
- **Reranking:** سرویس Jina Reranker API (`jina-reranker-v2-base-multilingual`) یا Cohere Rerank API (قابل تنظیم؛ با fallback به LLM listwise reranker در نبود کلید API).
- **Vector Database:** دیتابیس Qdrant (`qdrant-client`).
  - **قانون همزمانی:** در Docker و تمام محیط‌های چندپروسه‌ای استفاده از `QDRANT_MODE=server` (`http://qdrant:6333`) **الزامی** است. حالت `QDRANT_MODE=local` (`./data/qdrant`) به دلیل قفل تک‌پروسه‌ای روی فایل، فقط برای توسعهٔ تک‌پروسه‌ای محلی مجاز است.
- **Relational Cache & State DB:** دیتابیس SQLite با SQLAlchemy 2.0 (async) + `aiosqlite` و مقداردهی اولیه با `PRAGMA journal_mode=WAL;` و `PRAGMA busy_timeout=5000;` برای ایمنی در خواندن و نوشتن هم‌زمان.
- **Web & Document Parsing:** کتابخانه‌های `httpx` (async HTTP)، `trafilatura` (استخراج مقالات وب)، `PyMuPDF` (`fitz` برای PDF) و `youtube-transcript-api`.
- **Telegram Bot:** فریم‌ورک `aiogram` v3.x (async) که از طریق HTTP (`BACKEND_API_URL`) با FastAPI ارتباط برقرار می‌کند و مستقیماً فایل‌های SQLite/Qdrant را باز نمی‌کند.

### Frontend Web Application (TypeScript)
- **Framework:** فریم‌ورک Next.js 15 (App Router) + React 19 + TypeScript.
- **Styling & UI:** کتابخانهٔ Tailwind CSS + آیکون‌های `lucide-react`.
- **Markdown & Code Rendering:** پکیج‌های `react-markdown` + `remark-gfm` + `rehype-highlight` (با `dir="auto"` برای هر بلوک تا متن فارسی و کدهای LTR تمیز رندر شوند).
- **Fonts:** فونت `Vazirmatn` (از Google Fonts) برای رابط فارسی + `JetBrains Mono` برای بلوک‌های کد.
- **برندینگ کانال:** نمایش لوگوی رسمی DevTwitter (`frontend/public/images/devtwitter-logo.jpg`) در کارت اختصاصی معرفی منبع به همراه لینک‌های `https://t.me/DevTwitter` و `https://github.com/DevTwitter/devtwitter-data`.

---

## ۲. ساختار پوشه‌های پروژه (Directory Structure)

</div>

<div dir="ltr">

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

</div>

<div dir="rtl">

---

## ۳. متغیرهای محیطی (`.env.example`)

</div>

<div dir="ltr">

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

</div>

<div dir="rtl">

---

## ۴. قوانین کدنویسی برای مهندسان و AI Agentها
1. **Strict Async I/O:** در سراسر Backend از `httpx.AsyncClient`، `aiosqlite` و متدهای async کلاینت Qdrant استفاده شود. هرگز Event Loop در FastAPI را با درخواست هم‌زمان یا `time.sleep` مسدود نکنید.
2. **Cache Before Calling External APIs:** هرگونه دریافت URL و استخراج مدیا باید ابتدا `UrlCache` / `MediaCache` را در SQLite بر اساس هش SHA-256 بررسی کند.
3. **برابری نرمال‌سازی فارسی:** متن باید هم پیش از Indexing در BM25 و هم پیش از Query از طریق `utils/persian.py` عبور کند.
4. **Graceful Degradation و Backoff:** هر Extractor باید در بلوک `try/except` با Exponential Backoff + Jitter برای خطاهای `429`/`5xx` قرار گیرد و در صورت شکست، `status="failed"` + `error_reason` را در SQLite ثبت کند تا بقیهٔ پیام ایندکس شود.
5. **امنیت و پاکسازی مدیا:** پیش از دریافت URLهای خارجی، IP را در برابر SSRF بررسی کنید؛ روی آرشیوها کنترل Zip Bomb و Path Traversal اعمال کنید؛ فایل‌های موقت آپلودشده روی Gemini Files API را بلافاصله پس از استخراج حذف کنید.
6. **Type Safety:** استفاده از Pydantic v2 دقیق در Backend و TypeScript Interfaceهای دقیق در Frontend.
7. **عدم هاردکد کردن Secrets یا سال‌ها:** فایل‌های JSON سالانه باید به صورت پویا از مخزن GitHub کشف شوند.
8. **پاسخ‌های تمیز و بدون تکرار:** در پاسخ‌های عادی چت، متن تکراری دربارهٔ معرفی کانال درج نکنید؛ معرفی کانال در کارت اختصاصی وب و دستورهای `/start` و `/about` در تلگرام انجام می‌شود.

</div>
