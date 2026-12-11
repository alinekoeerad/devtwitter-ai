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

این پروژه باید دقیقاً فاز به فاز اجرا شود و پیش از ورود به فاز بعدی، گیت راستی‌آزمایی (Verification Checkpoint) مربوطه تکمیل گردد.

## نقشهٔ راه پایپ‌لاین اجرا

</div>

<div dir="ltr">

```mermaid
flowchart LR
    classDef p fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef gate fill:#1e293b,stroke:#38bdf8,color:#f8fafc

    P1["Phase 1: Core, DBs & Text Sync"]:::p --> P2["Phase 2: Multimodal & Web Extractors"]:::p
    P2 --> P3["Phase 3: RAG Engine & Eval Gate"]:::p
    P3 --> P4["Phase 4: Next.js 15 RTL Web UI"]:::gate
    P3 --> P5["Phase 5: Telegram Bot & Docker"]:::gate
```

</div>

<div dir="rtl">

## خلاصهٔ فازها

| فاز | هدف | گیت راستی‌آزمایی کلیدی | وضعیت |
| :--- | :--- | :--- | :--- |
| **Phase 1** | ساختاردهی، SQLite (WAL)، Qdrant، نرمال‌ساز فارسی و Text Sync | ذخیرهٔ ۵۰ پیام در SQLite + جستجوپذیر در Qdrant | `Pending` |
| **Phase 2** | استخراج‌گرهای Web، GitHub، YouTube، Vision، Audio، Video و PDF | کش ۲۰ پیام متنوع بدون خطا روی لینک‌های خراب | `Pending` |
| **Phase 3** | موتور Hybrid RAG، Reranker، Abstention، استریم API و Golden Eval | `Recall@5 >= 0.85` و `Citation Accuracy == 1.00` | `Pending` |
| **Phase 4** | وب‌اپلیکیشن Next.js 15 RTL + کامپوننت `ChannelAttributionCard.tsx` | استریم سرتاسری، مکالمهٔ پیگیری، فیلترها و لینک منابع | `Pending` |
| **Phase 5** | بات `aiogram` v3 (HTTP) + Docker Compose (Qdrant Server Mode) | اجرای هم‌زمان Web UI و Bot بدون خطای قفل دیتابیس | `Pending` |

---

## فاز ۱: ساختاردهی پروژه، دیتابیس‌ها و Ingestion متنی
**هدف:** راه‌اندازی ساختار پوشه‌ها، پیکربندی، ذخیره‌سازی SQLite (حالت WAL)، کالکشن هیبریدی Qdrant، نرمال‌ساز فارسی و Ingestion متنی اولیه از GitHub.

- [ ] ساخت ساختار پوشه‌های تعریف‌شده در [`docs/fa/TECH_STACK.md`](TECH_STACK.md) به همراه `requirements.txt` و `.env.example`.
- [ ] پیاده‌سازی `backend/app/config.py` با `pydantic-settings`.
- [ ] پیاده‌سازی `backend/app/utils/persian.py` برای نرمال‌سازی قطعی فارسی (`ي/ك` -> `ی/ک`، نیم‌فاصله و تبدیل اعداد به انگلیسی).
- [ ] پیاده‌سازی مدل‌های SQLite در `backend/app/db/sqlite.py` با `PRAGMA journal_mode=WAL;` و `PRAGMA busy_timeout=5000;`:
  - `Posts` (ذخیرهٔ `raw_hash`، متن نرمال‌سازی‌شده، متادیتا، `child_reply_ids`، `correction_notes` و وضعیت استخراج).
  - `UrlCache`، `MediaCache`، `SyncState`، `ChatSession` و `ChatMessage`.
- [ ] پیاده‌سازی `backend/app/db/qdrant.py` با پشتیبانی از هر دو حالت `server` (پیش‌فرض برای Docker و چندپروسه‌ای) و `local`، همراه با بردارهای Dense (`gemini-embedding-001`) + Sparse (`Qdrant/bm25`) و ایندکس‌های Payload (`year`, `date_unixtime`, `content_types`, `hashtags`).
- [ ] پیاده‌سازی `backend/app/ingestion/github_sync.py` و `text_parser.py` برای کشف پویا و دریافت `{YEAR}.json` از `DevTwitter/devtwitter-data`، بازسازی کدها و متن غنی، حل دوطرفهٔ `reply_to_message_id` / `child_reply_ids`، استخراج لینک‌ها/هشتگ‌ها و پشتیبانی از `--dry-run` در `scripts/run_sync.py`.

> [!TIP]
> **Verification Checkpoint فاز ۱:** اجرای `python -m scripts.run_sync --years 2025 --text-only --limit 50` و اطمینان از ذخیرهٔ ۵۰ پیام در SQLite و قابل جستجو بودن آن‌ها در Qdrant (شامل کوئری‌های فارسی نرمال‌سازی‌شده).

---

## فاز ۲: استخراج‌گرهای جامع Multimodal و وب
**هدف:** غنی‌سازی پیام‌ها با کانتکست عمیق از URLهای خارجی و تمامی پیوست‌های رسانه‌ای و اسناد تلگرام به صورت ایمن و Idempotent.

- [ ] پیاده‌سازی `backend/app/utils/security.py` (مسدودسازی SSRF + کنترل‌های Zip Bomb / Path Traversal) و `backend/app/utils/retry.py` (Exponential Backoff + Jitter برای خطاهای 429/5xx).
- [ ] پیاده‌سازی `backend/app/ingestion/web_extractor.py` برای مخازن GitHub (`README.md` + متادیتا)، رونویس YouTube (عبور امن در صورت بلاک IP) و مقالات وب با `httpx` + `trafilatura` همراه با بررسی SSRF، کنترل Semaphore (`MAX_CONCURRENT_EXTRACTIONS`) و کش SQLite.
- [ ] پیاده‌سازی `backend/app/ingestion/media_extractor.py` با ساخت آدرس از `media_domain` (`https://media.dvtw.ir/`):
  - تصاویر (`photo`, `image/*`) -> Gemini Vision OCR + خلاصهٔ فنی.
  - صوت/ویس (`voice_message`, `audio/*`) -> Gemini Files API (حذف پس از استخراج) -> رونویسی + خلاصه.
  - ویدیو/انیمیشن (`video_file`, `animation`, `video/*`) -> Gemini Files API (سقف `MAX_MEDIA_SIZE_MB=50` و حذف پس از پردازش).
  - اسناد (`application/pdf` با PyMuPDF + fallback به Vision؛ کد/متن UTF-8؛ بازبینی امن `.zip`/`.tar.gz`) و قالب‌بندی `poll`.
- [ ] یکپارچه‌سازی Extractorها در `backend/app/ingestion/pipeline.py` همراه با Parent-Child Semantic Chunking و ثبت لاگ برآورد هزینه.

> [!TIP]
> **Verification Checkpoint فاز ۲:** تست Ingestion روی ۲۰ پیام متنوع شامل تصویر، لینک وب، PDF و Poll؛ بررسی `MediaCache` و `UrlCache` در SQLite برای اطمینان از استخراج غنی، عدم توقف روی لینک‌های خراب/403 و باقی نماندن فایل موقت روی Gemini Files API.

---

## فاز ۳: موتور اصلی RAG، اندپوینت‌های FastAPI و هارنس ارزیابی
**هدف:** ساخت بازیابی ترکیبی مکالمه‌محور، Reranking، گیت امتناع، تولید پاسخ مستند، استریم API و ارزیابی خودکار.

- [ ] پیاده‌سازی `backend/app/rag/query_analyzer.py` (استفاده از `chat_history` برای بازنویسی سؤالات پیگیری به کوئری مستقل، استخراج فیلترهای سال/محتوا و تولید کوئری‌های فارسی نرمال‌سازی‌شده + انگلیسی).
- [ ] پیاده‌سازی `backend/app/rag/retriever.py` (جستجوی Hybrid RRF در Qdrant + Reranker با Jina/Cohere/LLM + وزن سبک `reaction_score` + Deduplication در سطح پست + گیت امتناع `RERANK_MIN_SCORE`).
- [ ] پیاده‌سازی `backend/app/rag/generator.py` (پرامپت مستند فارسی با ایزوله‌سازی Indirect Prompt Injection، ارجاعات `[Post #ID]`، بررسی Whitelist پس از تولید، پرهیز از تکرار کلیشه‌ای معرفی کانال در هر پیام و ساخت Payload منابع).
- [ ] پیاده‌سازی مسیرهای FastAPI (`routes_chat.py`, `routes_posts.py`, `routes_admin.py` و `/health`) شامل استریم SSE (`/api/v1/chat/stream`) و لاگ ساختاریافتهٔ تاخیر و مصرف توکن.
- [ ] ساخت `backend/eval/golden_dataset.json` (۳۰ تا ۵۰ سؤال منتخب از متن، OCR، وب، صوت/ویدیو، مکالمهٔ پیگیری و موارد خارج از آرشیو) و `backend/eval/run_eval.py`.

> [!TIP]
> **Verification Checkpoint فاز ۳:** پرسش از `/api/v1/chat` با سؤالاتی که پاسخشان فقط داخل تصویر یا لینک وب است، به همراه یک سؤال پیگیری و یک سؤال خارج از آرشیو؛ اجرای `python -m eval.run_eval` و تایید `Recall@5 >= 0.85` و `Citation Accuracy == 1.00`.

---

## فاز ۴: وب‌اپلیکیشن Next.js (رابط RTL)
**هدف:** ساخت رابط کاربری وب فارسی، واکنش‌گرا و دارای بخش اختصاصی معرفی کانال DevTwitter.

- [ ] مقداردهی اولیهٔ Next.js 15 + TypeScript + Tailwind CSS در `frontend/` با فونت `Vazirmatn` و چیدمان RTL (`<html lang="fa" dir="rtl">`).
- [ ] کپی [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg) به `frontend/public/images/devtwitter-logo.jpg` و ساخت کامپوننت `ChannelAttributionCard.tsx` (در Sidebar/Footer) برای معرفی `@DevTwitter` و `DevTwitter/devtwitter-data`.
- [ ] ساخت `ChatWindow.tsx` و `MessageBubble.tsx` با پشتیبانی از استریم توکن‌های SSE، ارسال `chat_history` چندمرحله‌ای، جداول Markdown و بلوک‌های کد دوجهته (`dir="auto"`) با Syntax Highlighting.
- [ ] ساخت `SourceCard.tsx` برای نمایش متادیتای پست تلگرام، برچسب‌ها (`متن`, `تصویر`, `لینک وب`, `فایل`, `صوت/ویدیو`)، پیش‌نمایش کانتکست استخراج‌شده و لینک‌های خارجی.
- [ ] ساخت `FilterSidebar.tsx` برای فیلتر بر اساس سال (`2020–2026+`) و نوع محتوا به همراه نمایش آمار آرشیو از `/api/v1/stats`.

> [!TIP]
> **Verification Checkpoint فاز ۴:** اجرای هم‌زمان Backend و Frontend به صورت محلی و بررسی کامل استریم چت، سؤالات پیگیری، رندر کدها، فیلترها، لینک منابع و کارت معرفی DevTwitter.

---

## فاز ۵: اتصال Telegram Bot و استقرار با Docker
**هدف:** اتصال بات تلگرام از طریق HTTP API و بسته‌بندی کامل استک چندسرویسه با Qdrant Server Mode.

- [ ] پیاده‌سازی `backend/app/bot/bot.py` و `handlers.py` با `aiogram` v3:
  - دستورهای `/start`، `/about` (معرفی `@DevTwitter` و `DevTwitter/devtwitter-data`)، `/help`، `/year <YYYY>`، `/stats` و دستور ادمین `/sync`.
  - پرسش‌وپاسخ مستقیم از طریق فراخوانی HTTP به FastAPI (`BACKEND_API_URL`) با حافظهٔ `session_id` هر چت، قالب‌بندی تمیز (بدون تکرار کلیشهٔ منبع در هر پاسخ) و دکمه‌های Inline Keyboard (`پست #8250 در کانال`).
- [ ] ساخت `docker-compose.yml` (شامل سرویس مستقل `qdrant` و سرویس‌های `backend`، `bot` و `frontend`)، `backend/Dockerfile`، `frontend/Dockerfile` و به‌روزرسانی `README.md`.

> [!TIP]
> **Verification Checkpoint فاز ۵:** اجرای کل استک با `docker-compose up --build` و اطمینان از کارکرد هم‌زمان Web UI و Telegram Bot روی Qdrant Server و SQLite (WAL) بدون هیچ خطای قفل شدن دیتابیس.

</div>
