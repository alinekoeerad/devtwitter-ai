<p align="center">
  <a href="../TECH_STACK.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="TECH_STACK.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../../README.fa.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <strong>⚙️ Tech Stack</strong> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

<div dir="rtl">

# پشتهٔ فناوری، ساختار پوشه‌ها و استانداردهای مهندسی

## ۱. پشتهٔ فناوری مصوب (Approved Tech Stack)

### Backend و Ingestion Worker (Python 3.11+)

| لایه | فناوری | نقش و نکات |
| :--- | :--- | :--- |
| **Web Framework** | FastAPI + Uvicorn | هستهٔ async-first برای REST و استریم SSE |
| **LLM & Multimodal** | `google-genai` (`gemini-2.5-flash` / `pro`) | استخراج Vision/Audio/Video، مسیریابی کوئری و تولید پاسخ؛ با پشتیبانی از APIهای سازگار با OpenAI |
| **Embeddings** | `gemini-embedding-001` + `fastembed` (`Qdrant/bm25`) | بردارهای Dense چندزبانه + Sparse BM25 روی متن نرمال‌سازی‌شدهٔ فارسی |
| **Reranking** | Jina Reranker v2 / Cohere Rerank v3.5 | بازرتبه‌بندی Cross-Encoder چندزبانه (با fallback به LLM در نبود کلید) |
| **Vector Database** | Qdrant (`qdrant-client`) | حالت `QDRANT_MODE=server` (`http://qdrant:6333`) برای Docker و چندپروسه‌ای |
| **Relational Cache** | SQLite + SQLAlchemy 2.0 + `aiosqlite` | جداول `Posts`، `UrlCache`، `MediaCache`، `SyncState`، `ChatSession`، `ChatMessage` |
| **Parsing & Scraping** | `httpx`, `trafilatura`, `PyMuPDF`, `youtube-transcript-api` | استخراج ناهمگام مقالات وب، PDF و رونویس YouTube |
| **Telegram Bot** | `aiogram` v3.x | بات ناهمگام متصل به FastAPI از طریق HTTP (`BACKEND_API_URL`) |

### Frontend Web Application (TypeScript)

| لایه | فناوری | نقش و نکات |
| :--- | :--- | :--- |
| **Framework** | Next.js 15 (App Router) + React 19 + TypeScript | رابط وب تایپ‌سیف با چیدمان کامل RTL |
| **Styling & Icons** | Tailwind CSS + `lucide-react` | طراحی واکنش‌گرا و برچسب‌های وضعیت |
| **Markdown & Code** | `react-markdown` + `remark-gfm` + `rehype-highlight` | اعمال `dir="auto"` روی هر بلوک برای رندر تمیز فارسی و کدهای LTR |
| **Typography & Brand** | `Vazirmatn` + `JetBrains Mono` + `devtwitter-logo.jpg` | کارت اختصاصی معرفی `@DevTwitter` در Sidebar/Footer |

> [!WARNING]
> **قوانین همزمانی و قفل فایل:**
> - **Qdrant:** در Docker و اجرای چندپروسه‌ای حتماً از `QDRANT_MODE=server` استفاده کنید. حالت `QDRANT_MODE=local` قفل تک‌پروسه‌ای دارد.
> - **SQLite:** اتصال را با `PRAGMA journal_mode=WAL;` و `PRAGMA busy_timeout=5000;` مقداردهی کنید.
> - **Telegram Bot:** همیشه از طریق HTTP (`BACKEND_API_URL`) به FastAPI متصل شود و هرگز فایل‌های محلی Qdrant/SQLite را مستقیماً باز نکند.

---

## ۲. ساختار پوشه‌های پروژه (Directory Structure)

<details>
<summary><strong>برای مشاهدهٔ درخت کامل پوشه‌های مخزن کلیک کنید</strong></summary>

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

</div>

<div dir="rtl">

</details>

---

## ۳. متغیرهای محیطی

| متغیر | مقدار پیش‌فرض | محدوده | کاربرد |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | — | الزامی | کلید Google Gemini API برای LLM، Vision، Audio، Video و Embeddings |
| `QDRANT_MODE` | `server` | Database | حالت `server` (Docker/چندپروسه‌ای) یا `local` (فقط توسعهٔ تک‌پروسه‌ای) |
| `RERANK_MIN_SCORE` | `0.25` | RAG Gate | حداقل امتیاز Reranker پیش از فعال شدن امتناع (Abstention) |
| `REACTION_BOOST_WEIGHT` | `0.05` | Ranking | وزن سبک `reaction_score` به عنوان Tie-Breaker در رتبه‌بندی |
| `MAX_MEDIA_SIZE_MB` | `50` | Ingestion | حداکثر حجم قابل دانلود برای فایل‌های صوتی/ویدیویی |
| `MAX_DAILY_API_COST_USD` | `10.0` | Cost Control | سقف هزینهٔ روزانهٔ API در فرآیند Ingestion |
| `BACKEND_API_URL` | `http://localhost:8000` | Bot / UI | آدرس FastAPI برای اتصال Telegram Bot و Frontend |

<details>
<summary><strong>برای مشاهدهٔ فایل کامل .env.example کلیک کنید</strong></summary>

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

</details>

---

## ۴. قوانین کدنویسی برای مهندسان و AI Agentها
1. **Strict Async I/O:** در سراسر Backend از `httpx.AsyncClient`، `aiosqlite` و متدهای async کلاینت Qdrant استفاده شود؛ هرگز Event Loop مسدود نشود.
2. **Cache First:** پیش از فراخوانی APIهای خارجی، `UrlCache` / `MediaCache` را با هش SHA-256 در SQLite بررسی کنید.
3. **برابری نرمال‌سازی فارسی:** متن پیش از Indexing و پیش از Query دقیقاً از `utils/persian.py` عبور کند.
4. **Graceful Degradation و Backoff:** Extractorها در `try/except` با Exponential Backoff + Jitter روی خطاهای `429`/`5xx` قرار گیرند و با ثبت `status="failed"` اجازهٔ ادامهٔ پایپ‌لاین را بدهند.
5. **امنیت و پاکسازی:** بررسی SSRF، کنترل Zip Bomb / Path Traversal و حذف فایل‌های موقت Gemini Files API پس از استخراج انجام شود.
6. **Type Safety و کشف پویا:** Pydantic v2 و TypeScript دقیق؛ فایل‌های JSON سالانه به صورت پویا از GitHub کشف شوند.
7. **پاسخ‌های تمیز و بدون تکرار:** معرفی کانال فقط در کارت وب و `/start` / `/about` تلگرام قرار می‌گیرد و در هر پاسخ تکرار نمی‌شود.

</div>
