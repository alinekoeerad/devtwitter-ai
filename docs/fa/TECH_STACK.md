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
| **Rate Limiting** | `slowapi` | محدودیت نرخ بر اساس IP / Session روی `/api/v1/chat*` (`CHAT_RATE_LIMIT`) |
| **LLM & Multimodal** | `google-genai` (`gemini-2.5-flash` / `pro`) | استخراج Vision/Audio/Video، مسیریابی تک‌فراخوانی Intent/Query و تولید پاسخ؛ با fallback سازگار با OpenAI |
| **Embeddings** | `gemini-embedding-001` + `fastembed` (`Qdrant/bm25`) | بردارهای Dense چندزبانه + Sparse BM25 روی متن نرمال‌سازی‌شدهٔ فارسی (بدون هدر متادیتا) |
| **Reranking** | Jina (`jina-reranker-v2-base-multilingual`) / Cohere (`rerank-v3.5`) | نسخه‌های ثابت Cross-Encoder با آستانه‌های مجزا (`JINA_MIN_SCORE`, `COHERE_MIN_SCORE`)؛ fallback دودویی `can_answer: bool` با LLM |
| **Vector Database** | Qdrant (`qdrant-client`) | حالت `QDRANT_MODE=server` (`http://qdrant:6333`)، کالکشن `devtwitter_gemini_emb_001`، شناسه‌های قطعی `uuid5` |
| **Relational Cache** | SQLite + SQLAlchemy 2.0 + `aiosqlite` | جداول `Posts` (`is_dirty`)، `UrlCache`، `MediaCache`، `SyncState`، `ChatSession`، `ChatMessage` |
| **Parsing & Scraping** | `httpx`, `trafilatura`, `PyMuPDF`, `youtube-transcript-api` | استخراج ناهمگام همراه با بررسی هاپ ریدایرکت SSRF (`follow_redirects=False`) |
| **Telegram Bot** | `aiogram` v3.x | بات ناهمگام متصل به FastAPI از طریق HTTP (`BACKEND_API_URL`) با هدر `X-Bot-Secret` |
| **Testing & Eval** | `pytest`, `pytest-asyncio` | تست‌های واحد خودکار برای نرمال‌ساز فارسی، SSRF، چانکینگ/dirty-flag و ماشین حالت استریم ارجاعات |

### Frontend Web Application (TypeScript)

| لایه | فناوری | نقش و نکات |
| :--- | :--- | :--- |
| **Framework** | Next.js 15 (App Router) + React 19 + TypeScript | رابط وب تایپ‌سیف RTL (`UUIDv4` `session_id`، فیلترهای پویا از `/api/v1/stats`) |
| **Styling & Icons** | Tailwind CSS + `lucide-react` | طراحی واکنش‌گرا و برچسب‌های وضعیت |
| **Markdown & Code** | `react-markdown` + `remark-gfm` + `rehype-highlight` | بلوک‌های `dir="auto"`؛ **مسدودسازی تگ‌های `<img>` راه‌دور دلخواه** (مجاز بودن فقط `https://media.dvtw.ir/` یا غیرفعال‌سازی) |
| **Typography & Brand** | `Vazirmatn` + `JetBrains Mono` + `devtwitter-logo.jpg` | کارت اختصاصی معرفی `@DevTwitter` در Sidebar/Footer |

> [!WARNING]
> **انضباط همزمانی و ذخیره‌سازی:**
> - **Qdrant:** از همان فاز ۱ با `QDRANT_MODE=server` از طریق `docker-compose.yml` اجرا شود. حالت `QDRANT_MODE=local` قفل تک‌پروسه‌ای دارد.
> - **SQLite WAL:** اتصال با `PRAGMA journal_mode=WAL;` و `PRAGMA busy_timeout=5000;` فقط روی **دیسک محلی** (هرگز NFS/شبکه) مقداردهی شود و تراکنش‌های نوشتن Ingestion کوتاه و دسته‌ای باشند.
> - **Telegram Bot:** همیشه از طریق HTTP (`BACKEND_API_URL`) با `X-Bot-Secret` به FastAPI متصل شود و فایل‌های محلی Qdrant/SQLite را مستقیماً باز نکند.

---

## ۲. ساختار پوشه‌های پروژه (Directory Structure)

<details>
<summary><strong>برای مشاهدهٔ درخت کامل پوشه‌های مخزن کلیک کنید</strong></summary>

</div>

<div dir="ltr">

```text
devtwitter-ai/
├── AGENTS.md                          # Concise operational rules for AI coding agents
├── docs/                              # Canonical specifications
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

</div>

<div dir="rtl">

</details>

---

## ۳. متغیرهای محیطی

| متغیر | مقدار پیش‌فرض | محدوده | کاربرد |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | — | الزامی | کلید Google Gemini API برای LLM، Vision، Audio، Video و Embeddings |
| `QDRANT_MODE` | `server` | Database | حالت `server` (Docker/چندپروسه‌ای) یا `local` (فقط توسعهٔ تک‌پروسه‌ای) |
| `QDRANT_COLLECTION_NAME` | `devtwitter_gemini_emb_001` | Database | نام نسخه‌دار کالکشن Qdrant متصل به مدل Embedding |
| `JINA_MIN_SCORE` | `0.25` | RAG Gate | آستانهٔ امتناع برای `jina-reranker-v2-base-multilingual` |
| `COHERE_MIN_SCORE` | `0.35` | RAG Gate | آستانهٔ امتناع برای Cohere `rerank-v3.5` |
| `REACTION_BOOST_WEIGHT` | `0.05` | Ranking | وزن Tie-Breaker برای `reaction_score` (نرمال‌سازی با `log1p`/صدک، پس از گیت) |
| `MAX_HISTORY_TURNS` | `8` | Session | پنجرهٔ لغزان نوبت‌های `ChatMessage` بارگذاری‌شده از سرور |
| `BOT_INTERNAL_SECRET` | `change_me_bot_secret` | Security | هدر مشترک `X-Bot-Secret` برای احراز هویت نشست‌های `tg_<chat_id>` |
| `CHAT_RATE_LIMIT` | `20/minute` | Security | محدودیت نرخ `slowapi` روی `/api/v1/chat*` |
| `MAX_DAILY_CHAT_COST_USD` | `5.0` | Cost Control | سقف هزینهٔ روزانهٔ API برای ترافیک چت زنده |
| `MAX_DAILY_INGESTION_COST_USD` | `10.0` | Cost Control | سقف هزینهٔ روزانهٔ API برای Ingestion و استخراج چندرسانه‌ای |
| `MAX_MEDIA_SIZE_MB` | `50` | Ingestion | حداکثر حجم قابل دانلود برای فایل‌های صوتی/ویدیویی |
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

</div>

<div dir="rtl">

</details>

---

## ۴. قوانین کدنویسی برای مهندسان و AI Agentها
1. **Strict Async I/O:** در سراسر Backend از `httpx.AsyncClient`، `aiosqlite` و متدهای async کلاینت Qdrant استفاده شود؛ هرگز Event Loop مسدود نشود.
2. **Cache First و تراکنش‌های کوتاه WAL:** پیش از فراخوانی APIهای خارجی، `UrlCache` / `MediaCache` با SHA-256 بررسی شوند و تراکنش‌های نوشتن SQLite کوتاه و دسته‌ای باشند.
3. **برابری فارسی و BM25:** متن پیش از Indexing و Query دقیقاً از `utils/persian.py` (تبدیل ZWNJ به فاصله برای BM25، حفظ شناسه‌های انگلیسی) عبور کند و هدر متادیتا از ورودی BM25 حذف شود.
4. **Upsert قطعی:** پیش از upsert نقاط `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")`، تمام نقاط قبلی `message_id` در Qdrant حذف شوند.
5. **امنیت و پاکسازی:** بررسی ریدایرکت SSRF (`follow_redirects=False` و فقط `http`/`https`)، کنترل Zip Bomb / Path Traversal، مسدودسازی `<img>` راه‌دور در `react-markdown` و حذف فوری فایل‌های آپلودشده روی Gemini Files API.
6. **Type Safety و کشف پویا:** Pydantic v2 و TypeScript دقیق؛ کشف پویای فایل‌های JSON سالانه از GitHub و فیلترهای سال UI از `GET /api/v1/stats` (بدون هاردکد کردن سال‌ها).
7. **پاسخ‌های تمیز و بدون تکرار:** معرفی کانال فقط در کارت وب و `/start` / `/about` تلگرام قرار می‌گیرد و در هر پاسخ تکرار نمی‌شود.

</div>
