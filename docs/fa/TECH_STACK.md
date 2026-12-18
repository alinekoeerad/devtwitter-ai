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

### Backend و Ingestion Worker (Python 3.11+؛ Docker/CI: 3.12)

| لایه | فناوری | نقش و نکات |
| :--- | :--- | :--- |
| **Web Framework** | FastAPI + Uvicorn | هستهٔ async-first برای REST و استریم SSE |
| **Rate Limiting** | `slowapi` | محدودیت نرخ بر اساس IP روی `/api/v1/chat*` (`CHAT_RATE_LIMIT`) |
| **LLM & Multimodal (آنلاین)** | `google-genai` (`gemini-2.5-flash` اصلی + `gemini-3.5-flash-lite` سریع) + OpenAI-compatible SDK (`openai`) | `gemini-3.5-flash-lite` با fallback خودکار `404` و `ThinkingConfig(thinking_budget=0)` روی JSON نسخه ۲.۵؛ پشتیبانی از Groq / OpenRouter `:free` و Groq Whisper (`whisper-large-v3-turbo`) |
| **Offline GPU Backfill (اختیاری)** | `faster-whisper` (`large-v3-turbo`) + `Qwen2.5-VL-7B-Instruct` (4-bit) + `ffmpeg` | ورکر مستقل GPU در Kaggle/Colab (`scripts/offline_media_worker.py` و `notebooks/colab_offline_media_gpu.ipynb`) با تبادل JSONL از طریق `scripts/media_cache_io.py` |
| **Embeddings (محلی بدون هزینه)** | `fastembed` (`intfloat/multilingual-e5-large`, 1024-dim) + `Qdrant/bm25` | Dense محلی روی CPU (`passage_embed` / `query_embed`) + Sparse BM25 روی متن نرمال‌سازی‌شدهٔ فارسی (بدون هدر متادیتا) |
| **Reranking** | Jina (`jina-reranker-v2-base-multilingual`) / Cohere (`rerank-v3.5`) | نسخه‌های ثابت Cross-Encoder با آستانه‌های مجزا (`JINA_MIN_SCORE`, `COHERE_MIN_SCORE`)؛ fallback دودویی `can_answer: bool` با LLM |
| **Vector Database** | Qdrant (`qdrant-client`) | حالت `QDRANT_MODE=server` (`http://qdrant:6333`)، کالکشن `devtwitter_multilingual_e5_large`، شناسه‌های قطعی `uuid5` |
| **Relational Cache** | SQLite + SQLAlchemy 2.0 + `aiosqlite` | جداول `Posts` (`is_dirty`)، `UrlCache`، `MediaCache`، `SyncState`، `ChatSession`، `ChatMessage`، `DailyQuota` |
| **Parsing & Scraping** | `httpx`, `trafilatura`, `PyMuPDF`, `youtube-transcript-api` | استخراج ناهمگام همراه با بررسی هاپ ریدایرکت SSRF (`follow_redirects=False`) |
| **Telegram Bot** | `aiogram` v3.x | استریم زنده SSE، HTML و کارت‌های `<blockquote>` در `formatting.py`، منوی `set_my_commands`، `/start` پویا، `/year` چندساله، `/api` (کلید موقت BYOK + سهمیه)، `/model` (انتخابگر زنده مدل Gemini)، `/new`، `X-Bot-Secret` |
| **Testing & CI** | `pytest`, `pytest-asyncio`, GitHub Actions (`.github/workflows/ci.yml`) | **۴۰ تست واحد خودکار** (`persian`, `SSRF`, `chunking`, `media_cache_io`, `citation_stream`, `quota_and_byok`, `bot_formatting`) + CI بیلد Next.js |

### Frontend Web Application (TypeScript)

| لایه | فناوری | نقش و نکات |
| :--- | :--- | :--- |
| **Framework** | Next.js 15.2 (`output: "standalone"`, App Router؛ پورت توسعهٔ محلی/داکر `3010:3000`) + React 19 + TypeScript 5.7 | رابط وب تایپ‌سیف RTL (`UUIDv4` `session_id`، فیلتر چندسالهٔ پویا `FilterBar`، `/api/v1/popular-questions`، BYOK `ApiSettingsModal`) |
| **Styling & Icons** | Tailwind CSS 3.4 + `lucide-react` 0.469 | تم تیره (`Logo Graphite`) و تم روشن (`Warm Soft Paper`) + برچسب‌های وضعیت |
| **Markdown & Code** | `react-markdown` 9 + `remark-gfm` 4 + `rehype-highlight` 7 + `highlight.js` 11.10.0 | بلوک‌های `dir="auto"`؛ **مسدودسازی تگ‌های `<img>` راه‌دور دلخواه** (مجاز بودن فقط `https://media.dvtw.ir/`) |
| **Typography & Brand** | `Vazirmatn` + `JetBrains Mono` + `devtwitter-logo.jpg` / `devtwitter-logo-light.jpg` | لوگوی هماهنگ با تم تیره/روشن، favicon مرورگر و کارت معرفی `@DevTwitter` |

> [!WARNING]
> **انضباط همزمانی و ذخیره‌سازی:**
>
> - **Qdrant:** از همان فاز ۱ با `QDRANT_MODE=server` از طریق `docker-compose.yml` اجرا شود. حالت `QDRANT_MODE=local` قفل تک‌پروسه‌ای دارد.
> - **SQLite WAL:** اتصال با `PRAGMA journal_mode=WAL;`، `PRAGMA busy_timeout=5000;`، `PRAGMA foreign_keys=ON;` و `PRAGMA synchronous=NORMAL;` فقط روی **دیسک محلی** (هرگز NFS/شبکه) مقداردهی شود و تراکنش‌های نوشتن Ingestion کوتاه و دسته‌ای باشند.
> - **Telegram Bot:** همیشه از طریق HTTP (`BACKEND_API_URL`) با `X-Bot-Secret` به FastAPI متصل شود و فایل‌های محلی Qdrant/SQLite را مستقیماً باز نکند.

---

## ۲. ساختار پوشه‌های پروژه (Directory Structure)

<details>
<summary><strong>برای مشاهدهٔ درخت کامل پوشه‌های مخزن کلیک کنید</strong></summary>

</div>

<div dir="ltr">

```text
devtwitter-ai/
├── .github/workflows/
│   └── ci.yml                         # Automated pytest + Next.js build CI
├── AGENTS.md                          # Concise operational rules for AI coding agents
├── notebooks/
│   ├── colab_full_backfill.ipynb      # Zero-cost 6-year Colab T4 GPU backfill + Drive checkpoint
│   └── colab_offline_media_gpu.ipynb  # Colab/Kaggle T4 GPU notebook running offline_media_worker.py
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

</div>

<div dir="rtl">

</details>

---

## ۳. متغیرهای محیطی

| متغیر | مقدار پیش‌فرض | محدوده | کاربرد |
| :--- | :--- | :--- | :--- |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-large` | Embeddings | مدل Dense محلی روی CPU با `fastembed` (بدون هزینهٔ API) |
| `EMBEDDING_DIM` | `1024` | Embeddings | ابعاد بردار خروجی برای `intfloat/multilingual-e5-large` |
| `QDRANT_COLLECTION_NAME` | `devtwitter_multilingual_e5_large` | Database | نام نسخه‌دار کالکشن Qdrant متصل به مدل Embedding |
| `LLM_PROVIDER` | `gemini` | LLM | `gemini` (`google-genai`) یا `openai_compat` (Groq / OpenRouter `:free`) |
| `GEMINI_API_KEY` | — | LLM / Media | کلید Google Gemini API (پیش‌فرض برای Multimodal تدریجی و چت) |
| `OPENAI_COMPAT_BASE_URL` | — | LLM | آدرس پایهٔ اختیاری سازگار با OpenAI (مثل Groq / OpenRouter) |
| `OPENAI_COMPAT_API_KEY` | — | LLM | کلید اختیاری برای چت و مسیریابی کوئری سازگار با OpenAI |
| `GROQ_API_KEY` | — | Audio | کلید اختیاری Groq برای Whisper رایگان (`whisper-large-v3-turbo`) |
| `SKIP_ANIMATIONS` | `true` | Media Filter | رد کردن GIFها (`animation`) و `sticker` از پردازش سنگین |
| `IMAGE_OCR_MAX_CAPTION_CHARS` | `300` | Media Filter | اولویت‌دهی OCR به تصاویر با کپشن کوتاه |
| `SKIP_BANNER_IMAGES_WITH_LINKS` | `true` | Media Filter | رد کردن بنرهای خبری در پست‌هایی که لینک مقالهٔ خارجی دارند |
| `VIDEO_EXTRACT_MODE` | `audio_keyframes` | Media Filter | `audio_keyframes` (تراک صوتی `ffmpeg` + ۲–۳ فریم) یا `raw_upload` |
| `JINA_MIN_SCORE` | `0.25` | RAG Gate | آستانهٔ امتناع برای `jina-reranker-v2-base-multilingual` |
| `COHERE_MIN_SCORE` | `0.35` | RAG Gate | آستانهٔ امتناع برای Cohere `rerank-v3.5` |
| `MAX_HISTORY_TURNS` | `8` | Session | پنجرهٔ لغزان نوبت‌های `ChatMessage` بارگذاری‌شده از سرور |
| `DEFAULT_DAILY_FREE_QUOTA` | `20` | Quota | سقف پرسش روزانه رایگان به ازای هر IP (وب) / چت (تلگرام)؛ معاف با `X-Admin-Key` یا کلید شخصی موقت BYOK `X-Gemini-Api-Key` |
| `FAST_LLM_MODEL` | `gemini-3.5-flash-lite` | LLM | مدل سریع مسیریابی و JSON (با fallback خودکار روی `PRIMARY_LLM_MODEL` در خطای `404`) |
| `FASTEMBED_HOST_CACHE` | `./data/fastembed_cache` | Embeddings | مسیر کش لینوکسی ONNX روی میزبان برای Docker (متغیر `docker-compose.yml`) |
| `FASTEMBED_CACHE_PATH` | `/app/fastembed_cache` | Embeddings | مسیر کش ONNX درون کانتینر که توسط `qdrant.py` خوانده می‌شود |
| `GITHUB_REPO` | `DevTwitter/devtwitter-data` | Ingestion | مخزن منبع GitHub برای فایل‌های JSON سالانهٔ تلگرام |
| `SQLITE_BATCH_SIZE` | `50` | Database | اندازهٔ دسته (Batch) برای ثبت تراکنش‌های SQLite WAL |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Frontend | آدرس پایهٔ FastAPI که در باندل کلاینت Next.js قرار می‌گیرد |
| `TELEGRAM_ADMIN_IDS` | — | Telegram | شناسه‌های عددی تلگرام ادمین‌های مجاز برای `/sync` |
| `ALLOWED_ORIGINS` | `http://localhost:3010,...` | Security | دامنه‌های مجاز CORS برای FastAPI |
| `BOT_INTERNAL_SECRET` | `change_me_bot_secret` | Security | هدر مشترک `X-Bot-Secret` برای احراز هویت نشست‌های `tg_<chat_id>` |
| `CHAT_RATE_LIMIT` | `20/minute` | Security | محدودیت نرخ `slowapi` بر اساس IP روی `/api/v1/chat*` |
| `MAX_DAILY_CHAT_COST_USD` | `5.0` | Cost Control | سقف هزینهٔ روزانهٔ API برای ترافیک چت زنده |
| `MAX_DAILY_INGESTION_COST_USD` | `10.0` | Cost Control | سقف هزینهٔ روزانهٔ API برای Ingestion تدریجی Multimodal |

<details>
<summary><strong>برای مشاهدهٔ فایل کامل .env.example کلیک کنید</strong></summary>

</div>

<div dir="ltr">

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

</div>

<div dir="rtl">

</details>

---

## ۴. قوانین کدنویسی برای مهندسان و AI Agentها

1. **Strict Async I/O:** در سراسر Backend از `httpx.AsyncClient`، `aiosqlite` و متدهای async کلاینت Qdrant استفاده شود؛ هرگز Event Loop مسدود نشود (استنتاج محلی CPU `fastembed` در مسیرهای API از طریق `asyncio.to_thread` اجرا شود).
2. **Cache First و تراکنش‌های کوتاه WAL:** پیش از فراخوانی APIهای خارجی، `UrlCache` / `MediaCache` با SHA-256 بررسی شوند و تراکنش‌های نوشتن SQLite کوتاه و دسته‌ای باشند.
3. **برابری E5 و BM25:** در زمان Index از `passage_embed` و در زمان Query از `query_embed` استفاده شود؛ متن BM25 دقیقاً از `utils/persian.py` (تبدیل ZWNJ به فاصله، حفظ شناسه‌های انگلیسی) عبور کند و هدر متادیتا از ورودی BM25 حذف شود.
4. **Upsert قطعی:** پیش از upsert نقاط `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")`، تمام نقاط قبلی `message_id` در Qdrant حذف شوند.
5. **امنیت و پاکسازی:** بررسی ریدایرکت SSRF (`follow_redirects=False` و فقط `http`/`https`)، کنترل Zip Bomb / Path Traversal، مسدودسازی `<img>` راه‌دور در `react-markdown` و حذف فوری فایل‌های آپلودشده روی Gemini Files API.
6. **Type Safety و کشف پویا:** Pydantic v2 و TypeScript دقیق؛ کشف پویای فایل‌های JSON سالانه از GitHub و فیلترهای سال UI از `GET /api/v1/stats` (بدون هاردکد کردن سال‌ها).
7. **پاسخ‌های تمیز و بدون تکرار:** معرفی کانال فقط در کارت وب و `/start` / `/about` تلگرام قرار می‌گیرد و در هر پاسخ تکرار نمی‌شود.

</div>
