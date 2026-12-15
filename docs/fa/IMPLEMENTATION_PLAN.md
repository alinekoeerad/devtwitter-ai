<p align="center">
  <a href="../IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../../README.fa.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <strong>🗺️ Implementation Plan</strong>
</p>

<div dir="rtl">

# برنامهٔ اجرایی مرحله‌بندی‌شده (Phased Implementation Plan)

این پروژه باید فاز به فاز اجرا شود و پیش از ورود به فاز بعدی، گیت راستی‌آزمایی (Verification Checkpoint) مربوطه تکمیل گردد. **فازهای ۴ و ۵ پس از پایان فاز ۳ می‌توانند به صورت موازی اجرا شوند** (یا در اجرای تک‌ایجنتی به ترتیب انجام گیرند).

## نقشهٔ راه پایپ‌لاین اجرا

</div>

<div dir="ltr">

```mermaid
flowchart LR
    classDef p fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef bf fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef gate fill:#1e293b,stroke:#38bdf8,color:#f8fafc

    P1["Phase 1: Core, Qdrant Compose, Local E5 & Text Sync"]:::p --> P2["Phase 2: Web/Media Extractors & Offline GPU Bridge"]:::p
    P2 --> BF["Corpus Backfill (1+ Yr text,web + Sampled/GPU image)"]:::bf
    BF --> P3["Phase 3: RAG Engine, Streaming Guard & Eval Gate"]:::p
    P3 --> P4["Phase 4: Next.js 15 RTL Web UI"]:::gate
    P3 --> P5["Phase 5: Telegram Bot & Full Docker"]:::gate
```

</div>

<div dir="rtl">

## خلاصهٔ فازها

| فاز | هدف | گیت راستی‌آزمایی کلیدی | وضعیت |
| :--- | :--- | :--- | :--- |
| **Phase 1** | ساختاردهی، Qdrant Compose، SQLite (WAL)، Local E5 + BM25، Text Sync و تست‌های واحد | ۵۰ پیام در SQLite + Qdrant (`devtwitter_multilingual_e5_large`) با هزینهٔ Embedding صفر؛ عبور `test_persian` و `test_chunking` | `Pending` |
| **Phase 2** | استخراج‌گرهای Web/Doc، فیلتر هوشمند مدیا، Offline GPU `media_cache_io.py` و Corpus Backfill | کش ۲۰ پیام متنوع؛ عبور `test_security` و `test_media_cache_io`؛ Backfill حداقل ۱ سال `text,web` + نمونه/GPU `image` | `Pending` |
| **Phase 3** | نشست‌های سمت سرور، LLM مستقل از ارائه‌دهنده، Intent Routing، ماشین حالت استریم ارجاعات، Eval و تست‌های واحد | `test_citation_stream` (`1.00`)، `Recall@5 >= 0.85`، `MRR@5 >= 0.70`، `Faithfulness >= 0.90`، `Abstention >= 0.90` + 95% CI + TTFT | `Pending` |
| **Phase 4** | وب‌اپلیکیشن Next.js 15 RTL (`UUIDv4`، فیلتر پویای سال، مسدودسازی `<img>`، Attribution Card) | استریم سرتاسری، مکالمهٔ پیگیری، فیلتر پویا، لینک منابع و کارت معرفی | `Pending` |
| **Phase 5** | بات `aiogram` v3 (`X-Bot-Secret`) + Docker Compose کامل | اجرای هم‌زمان Web UI و Bot روی Qdrant Server و SQLite WAL بدون خطای قفل | `Pending` |

---

## فاز ۱: ساختاردهی پروژه، دیتابیس‌ها و Ingestion متنی بدون هزینه
**هدف:** راه‌اندازی ساختار پوشه‌ها، `docker-compose.yml` حداقلی برای Qdrant، ذخیره‌سازی SQLite (WAL روی دیسک محلی)، کالکشن هیبریدی Qdrant با `fastembed` محلی روی CPU (`intfloat/multilingual-e5-large`)، نرمال‌ساز فارسی، Ingestion متنی از GitHub و تست‌های واحد.

- [ ] ساخت ساختار پوشه‌های تعریف‌شده در [`docs/fa/TECH_STACK.md`](TECH_STACK.md) به همراه `requirements.txt`، `.env.example` و یک `docker-compose.yml` حداقلی برای اجرای سرویس `qdrant` (حالت `QDRANT_MODE=server` از همان فاز ۱ الزامی است).
- [ ] پیاده‌سازی `backend/app/config.py` با `pydantic-settings` (شامل `EMBEDDING_MODEL=intfloat/multilingual-e5-large`، `EMBEDDING_DIM=1024`، `QDRANT_COLLECTION_NAME=devtwitter_multilingual_e5_large`، تنظیمات چندارائه‌دهنده‌ای LLM/Groq Whisper و فلگ‌های فیلتر هوشمند مدیا).
- [ ] پیاده‌سازی `backend/app/utils/persian.py` برای نرمال‌سازی استاندارد فارسی (`ي/ك` -> `ی/ک`، اعداد فارسی/عربی -> ASCII، تبدیل ZWNJ به فاصله برای BM25 ضمن حفظ `clean_text` و شناسه‌های انگلیسی مثل `useEffect` و `--max-old-space-size`).
- [ ] پیاده‌سازی مدل‌های SQLite در `backend/app/db/sqlite.py` با `PRAGMA journal_mode=WAL;` و `PRAGMA busy_timeout=5000;` (فقط دیسک محلی، تراکنش‌های نوشتن کوتاه و دسته‌ای):
  - `Posts` (`raw_hash`، `is_dirty`، `normalized_text`، متادیتا، `child_reply_ids`، `correction_notes`، وضعیت استخراج).
  - `UrlCache`، `MediaCache`، `SyncState`، `ChatSession` و `ChatMessage`.
- [ ] پیاده‌سازی `backend/app/db/qdrant.py` برای ایجاد کالکشن `devtwitter_multilingual_e5_large` با بردارهای Dense محلی CPU (`intfloat/multilingual-e5-large` با `passage_embed` در زمان Index و `query_embed` در زمان Query همراه با هدر متادیتا) + Sparse (`Qdrant/bm25` **بدون** هدر متادیتا)، ایندکس‌های Payload (`year`, `date_unixtime`, `content_types`, `hashtags`)، حذف نقاط قدیمی بر اساس `message_id` و شناسه‌های قطعی `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")`.
- [ ] پیاده‌سازی `backend/app/ingestion/github_sync.py` و `text_parser.py` برای کشف پویای `{YEAR}.json` از `DevTwitter/devtwitter-data`، بازسازی کدها و متن غنی، حل دوطرفهٔ **Reply Threads** (علامت‌گذاری والد با `is_dirty=True` هنگام دریافت ریپلای جدید)، استخراج لینک‌ها/هشتگ‌ها و پشتیبانی از `--dry-run` (گزارش کامل موجودی مدیا: تعداد، MB به تفکیک نوع، **تعداد فیلترشده در برابر قابل پردازش**، برآورد هزینه)، `--tiers` و `--limit` در `scripts/run_sync.py`.
- [ ] افزودن تست‌های واحد `pytest` در `backend/tests/test_persian.py` و `backend/tests/test_chunking.py` (پوشش ZWNJ، حفظ شناسه‌های انگلیسی، `is_dirty`، قطعیت `uuid5` و حذف چانک‌های قدیمی).

> [!TIP]
> **Verification Checkpoint فاز ۱:** اجرای `docker-compose up -d qdrant`، اجرای `pytest backend/tests/test_persian.py backend/tests/test_chunking.py`، سپس اجرای `python -m scripts.run_sync --years 2025 --tiers text --limit 50` و تایید ذخیرهٔ ۵۰ پیام در SQLite و قابل جستجو بودن آن‌ها در Qdrant (`devtwitter_multilingual_e5_large`) بدون هیچ فراخوانی API برای Embedding.

---

## فاز ۲: استخراج‌گرهای جامع، فیلتر هوشمند، Offline GPU Backfill و Corpus Backfill
**هدف:** غنی‌سازی پیام‌ها با استخراج‌گرهای وب/سند/مدیا، پیاده‌سازی پیش‌فیلترینگ هوشمند مدیا و تبادل `MediaCache` آفلاین GPU (Kaggle/Colab)، و سپس پر کردن آرشیو ارزیابی.

- [ ] پیاده‌سازی `backend/app/utils/security.py` (بررسی هاپ ریدایرکت SSRF با `follow_redirects=False`، مجاز بودن فقط `http`/`https`، کنترل‌های Zip Bomb و Path Traversal) و `backend/app/utils/retry.py` (Exponential Backoff + Jitter برای `429`/`5xx`).
- [ ] پیاده‌سازی `backend/app/ingestion/web_extractor.py` برای مخازن GitHub (`README.md` + متادیتا)، رونویس YouTube (عبور امن در صورت بلاک IP) و مقالات وب با `httpx` (`follow_redirects=False` + بررسی هر هاپ) + `trafilatura` همراه با Semaphore (`MAX_CONCURRENT_EXTRACTIONS`) و کش SQLite.
- [ ] پیاده‌سازی `backend/app/ingestion/media_extractor.py` با ساخت آدرس از `media_domain` (`https://media.dvtw.ir/`) همراه با پیش‌فیلترینگ هوشمند و APIهای تدریجی:
  - رد کردن `animation` (GIFها) و `sticker` از پردازش سنگین (`SKIP_ANIMATIONS=true`).
  - تصاویر (`photo`, `image/*`): اولویت‌دهی به تصاویر با کپشن کوتاه یا بدون لینک مقالهٔ خارجی (`IMAGE_OCR_MAX_CAPTION_CHARS=300`، `SKIP_BANNER_IMAGES_WITH_LINKS=true`) -> Gemini Flash Vision OCR + خلاصهٔ فنی.
  - صوت/ویس (`voice_message`, `audio/*`) -> Groq Whisper (`whisper-large-v3-turbo`) یا fallback به Gemini Flash.
  - ویدیو (`video_file`, `video/*`) -> حالت پیش‌فرض `VIDEO_EXTRACT_MODE=audio_keyframes` (رونویسی تراک صوتی `ffmpeg` + ۲–۳ فریم کلیدی)؛ آپلود خام ۵۰ مگابایتی با Gemini Files API (با حذف پس از پردازش) فقط در صورت فعال‌سازی صریح.
  - اسناد (`application/pdf` با PyMuPDF + fallback به Vision؛ کد/متن UTF-8؛ بازبینی امن `.zip`/`.tar.gz`) و قالب‌بندی `poll`.
- [ ] پیاده‌سازی `backend/scripts/media_cache_io.py` (`--export-pending media_manifest.jsonl`، `--import-cache media_cache.jsonl` با علامت‌گذاری `is_dirty=True` روی پست‌های متاثر) و `backend/scripts/offline_media_worker.py` (اسکریپت مستقل GPU در Kaggle/Colab با `faster-whisper` `large-v3-turbo` + `Qwen2.5-VL-7B-Instruct` 4-bit).
- [ ] یکپارچه‌سازی Extractorها در `backend/app/ingestion/pipeline.py` با سلسله‌مراتب **Post-to-Chunk Hierarchy** و رعایت سقف `MAX_DAILY_INGESTION_COST_USD`.
- [ ] افزودن تست‌های واحد `pytest` در `backend/tests/test_security.py` (مسدودسازی هاپ‌های ریدایرکت SSRF، رد کردن پروتکل‌های غیر `http`/`https` و رد کردن Zip Bomb / Path Traversal) و `backend/tests/test_media_cache_io.py` (خروجی manifest، import تکراری/Idempotent کش و انتشار `is_dirty=True`).
- [ ] **Corpus Backfill:** اجرای `python -m scripts.run_sync --years 2025 --tiers text,web` (یک سال کامل با هزینهٔ Embedding صفر) به همراه دادهٔ `image` نمونه‌گیری‌شده یا importشده از GPU آفلاین (`--tiers text,web,image` یا `media_cache_io.py --import-cache` + `run_sync.py`) پیش از ارزیابی فاز ۳.

> [!TIP]
> **Verification Checkpoint فاز ۲:** اجرای `pytest backend/tests/test_security.py backend/tests/test_media_cache_io.py`؛ تست Ingestion روی ۲۰ پیام متنوع؛ تایید حذف GIF/Sticker توسط فیلتر هوشمند، پر شدن تمیز `MediaCache`/`UrlCache`، عدم کرش روی لینک‌های خراب/403 و تکمیل Corpus Backfill یک‌سالهٔ `text,web` + نمونه/GPU `image`.

---

## فاز ۳: موتور اصلی RAG، اندپوینت‌های FastAPI و هارنس ارزیابی
**هدف:** ساخت مدیریت نشست سمت سرور، فراخوانی LLM مستقل از ارائه‌دهنده، Intent Routing، بازیابی هیبریدی با `query_embed` محلی، Reranking کالیبره‌شده، محافظت استریم ارجاعات و ارزیابی خودکار.

- [ ] پیاده‌سازی تاریخچهٔ سمت سرور `ChatSession` / `ChatMessage` (`MAX_HISTORY_TURNS=8`) در `routes_chat.py` (حذف `chat_history` از بدنهٔ درخواست؛ اجباری شدن `UUIDv4` در وب و `X-Bot-Secret` برای `tg_<chat_id>`؛ افزودن `slowapi` با `CHAT_RATE_LIMIT` و سقف `MAX_DAILY_CHAT_COST_USD`).
- [ ] پیاده‌سازی کلاینت LLM مستقل از ارائه‌دهنده (Provider-Agnostic) با پشتیبانی از `google-genai` (Gemini Flash) و APIهای رایگان سازگار با OpenAI (Groq، OpenRouter `:free`) از طریق `.env`.
- [ ] پیاده‌سازی `backend/app/rag/query_analyzer.py` (یک فراخوانی ساختاریافتهٔ LLM برای تولید `intent` (`retrieve` | `history_only` | `chitchat`؛ پیش‌فرض `retrieve` در موارد مبهم)، بازنویسی مستقل، فیلترهای سال/محتوا و معادل‌های FA/EN).
- [ ] پیاده‌سازی `backend/app/rag/retriever.py` (استفاده از `fastembed` `query_embed` محلی + جستجوی Hybrid RRF در Qdrant -> Reranker نسخه‌ثابت‌شده `jina-reranker-v2-base-multilingual` / `rerank-v3.5` / `can_answer: bool` با LLM -> **گیت امتناع پیش از** بوست `log1p`/صدک `reaction_score` -> Deduplication در سطح پست).
- [ ] پیاده‌سازی `backend/app/rag/generator.py` (پرامپت مستند فارسی همراه با تاریخ پست‌ها برای آگاهی زمانی، تگ‌های Indirect Prompt Injection، پرهیز از تکرار کلیشه‌ای معرفی کانال در هر پیام و **ماشین حالت استریم ارجاعات** که فقط روی `[` + پیشوند `Post #` بافر می‌کند تا `arr[0]` تاخیر نخورد، با Whitelist شامل `cited_post_ids` نوبت‌های قبل در `history_only` اعتبارسنجی می‌کند و متن پاکسازی‌شده را در `ChatMessage` ذخیره می‌نماید).
- [ ] پیاده‌سازی مسیرهای FastAPI (`routes_chat.py`, `routes_posts.py`, `routes_admin.py`, `/health`) همراه با استریم SSE (`/api/v1/chat/stream`) و ثبت TTFT و تاخیر مراحل.
- [ ] افزودن تست‌های واحد `pytest` در `backend/tests/test_citation_stream.py` برای اثبات `Citation ID Validity == 1.00`، نبود تاخیر روی `arr[0]`، Whitelist در `history_only` و ذخیره‌سازی متن پاکسازی‌شده در DB.
- [ ] ساخت `backend/eval/golden_dev.json` (~۲۵ سؤال برای تنظیم آستانه‌ها)، `backend/eval/golden_test.json` (~۲۵ تا ۳۵ سؤال نگهداشته‌شده شامل حالت‌های ZWNJ مثل `می‌خواهم/میخواهم` و جفت‌های دوزبانه مثل `داکر/Docker`) و `backend/eval/run_eval.py` (گزارش `Recall@5`، `MRR@5`، `Faithfulness` با LLM-as-a-Judge، `Abstention Accuracy` و **بازهٔ اطمینان ۹۵٪**).

> [!TIP]
> **Verification Checkpoint فاز ۳:** اجرای `pytest backend/tests/test_citation_stream.py`؛ تست `/api/v1/chat` با سؤالات متکی به تصویر/لینک وب، سؤال پیگیری و سؤال خارج از آرشیو؛ اجرای `python -m eval.run_eval` روی `golden_test.json` و تایید `Recall@5 >= 0.85`، `MRR@5 >= 0.70`، `Faithfulness >= 0.90`، `Abstention Accuracy >= 0.90` و اهداف TTFT (`p50 <= 1.5s`, `p95 <= 3.0s`).

---

## فاز ۴: وب‌اپلیکیشن Next.js (رابط RTL) — *قابل اجرا به صورت موازی با فاز ۵*
**هدف:** ساخت رابط کاربری وب فارسی، واکنش‌گرا، دارای بخش اختصاصی معرفی DevTwitter و محافظت Markdown.

- [ ] مقداردهی اولیهٔ Next.js 15 + TypeScript + Tailwind CSS در `frontend/` با فونت `Vazirmatn` و چیدمان RTL (`<html lang="fa" dir="rtl">`).
- [ ] کپی [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg) به `frontend/public/images/devtwitter-logo.jpg` و ساخت کامپوننت `ChannelAttributionCard.tsx` (در Sidebar/Footer) برای معرفی `@DevTwitter` و `DevTwitter/devtwitter-data`.
- [ ] ساخت `ChatWindow.tsx` و `MessageBubble.tsx` با تولید/نگهداری `session_id` از نوع `UUIDv4` (بدون ارسال `chat_history` در بدنهٔ درخواست)، مصرف استریم SSE، رندر کدهای `dir="auto"` و **مسدودسازی تگ‌های `<img>` راه‌دور دلخواه** در `react-markdown` (مجاز بودن فقط `https://media.dvtw.ir/` یا غیرفعال‌سازی کامل).
- [ ] ساخت `SourceCard.tsx` برای نمایش متادیتای پست تلگرام، برچسب‌ها (`متن`, `تصویر`, `لینک وب`, `فایل`, `صوت/ویدیو`)، پیش‌نمایش کانتکست استخراج‌شده و لینک‌های خارجی.
- [ ] ساخت `FilterSidebar.tsx` با پر کردن پویای فیلترهای سال از `GET /api/v1/stats` (بدون لیست سال‌های هاردکدشده) در کنار فیلتر نوع محتوا و آمار آرشیو.

> [!TIP]
> **Verification Checkpoint فاز ۴:** اجرای هم‌زمان Backend و Frontend به صورت محلی و بررسی کامل استریم چت، مکالمات چندمرحله‌ای سمت سرور، فیلترهای پویای سال، مسدودسازی `<img>` راه‌دور، لینک منابع و کارت معرفی DevTwitter.

---

## فاز ۵: اتصال Telegram Bot و استقرار کامل Docker — *قابل اجرا به صورت موازی با فاز ۴*
**هدف:** اتصال بات تلگرام از طریق HTTP API احراز هویت‌شده و تکمیل `docker-compose.yml` برای تمام سرویس‌ها.

- [ ] پیاده‌سازی `backend/app/bot/bot.py` و `handlers.py` با `aiogram` v3:
  - دستورهای `/start`، `/about` (معرفی `@DevTwitter` و `DevTwitter/devtwitter-data`)، `/help`، `/year <YYYY>`، `/stats` و دستور ادمین `/sync`.
  - پرسش‌وپاسخ مستقیم با فراخوانی HTTP به FastAPI (`BACKEND_API_URL`) همراه با هدر `X-Bot-Secret` (`BOT_INTERNAL_SECRET`) و `session_id="tg_<chat_id>"`، قالب‌بندی تمیز (بدون تکرار کلیشهٔ منبع در هر پاسخ) و دکمه‌های Inline Keyboard (`پست #8250 در کانال`).
- [ ] توسعهٔ `docker-compose.yml` (ساخته‌شده در فاز ۱) با افزودن سرویس‌های `backend`، `bot` و `frontend` در کنار `qdrant`، ساخت `backend/Dockerfile` و `frontend/Dockerfile` و به‌روزرسانی `README.md`.

> [!TIP]
> **Verification Checkpoint فاز ۵:** اجرای کل استک با `docker-compose up --build` و اطمینان از کارکرد هم‌زمان Web UI و Telegram Bot روی Qdrant Server و SQLite (WAL) بدون هیچ خطای قفل شدن دیتابیس و تایید ایزوله‌سازی نشست‌های `tg_*`.

</div>
