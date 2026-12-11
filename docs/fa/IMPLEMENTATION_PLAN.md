<p align="center">
  <a href="../IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-2563eb?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<div dir="rtl">

# برنامهٔ اجرایی مرحله‌بندی‌شده (Phased Implementation Plan)

این پروژه باید دقیقاً فاز به فاز اجرا شود و پیش از ورود به فاز بعدی، Checkpoint مربوطه راستی‌آزمایی گردد.

---

## فاز ۱: ساختاردهی پروژه، دیتابیس‌ها و Ingestion متنی
**هدف:** راه‌اندازی ساختار پوشه‌ها، پیکربندی، ذخیره‌سازی SQLite (حالت WAL)، کالکشن هیبریدی Qdrant، نرمال‌ساز فارسی و Ingestion متنی اولیه از GitHub.

1. ساخت ساختار پوشه‌های تعریف‌شده در [`docs/fa/TECH_STACK.md`](TECH_STACK.md) به همراه `requirements.txt` و `.env.example`.
2. پیاده‌سازی `backend/app/config.py` با `pydantic-settings`.
3. پیاده‌سازی `backend/app/utils/persian.py` برای نرمال‌سازی قطعی فارسی (`ي/ك` -> `ی/ک`، نیم‌فاصله و تبدیل اعداد به انگلیسی).
4. پیاده‌سازی مدل‌های SQLite در `backend/app/db/sqlite.py` با `PRAGMA journal_mode=WAL;` و `PRAGMA busy_timeout=5000;`:
   - `Posts` (ذخیرهٔ `raw_hash`، متن نرمال‌سازی‌شده، متادیتا، `child_reply_ids`، `correction_notes` و وضعیت استخراج).
   - `UrlCache` (کش صفحات وب بر اساس SHA-256 آدرس).
   - `MediaCache` (کش خروجی‌های Multimodal بر اساس مسیر/هش مدیا).
   - `SyncState` (ثبت SHA فایل‌های GitHub و آخرین `message_id` همگام‌سازی‌شده).
   - `ChatSession` و `ChatMessage` (ذخیرهٔ تاریخچهٔ مکالمهٔ چندمرحله‌ای).
5. پیاده‌سازی `backend/app/db/qdrant.py` با پشتیبانی از هر دو حالت `server` (پیش‌فرض برای Docker و چندپروسه‌ای) و `local`، به همراه تعریف کالکشن Qdrant با بردارهای Dense (`gemini-embedding-001`) و Sparse (`Qdrant/bm25`) و ایندکس‌های Payload (`year`, `date_unixtime`, `content_types`, `hashtags`).
6. پیاده‌سازی `backend/app/ingestion/github_sync.py` و `text_parser.py` برای کشف پویا و دریافت فایل‌های `{YEAR}.json` از `DevTwitter/devtwitter-data`، بازسازی کدها و متن غنی، حل دوطرفهٔ `reply_to_message_id` / `child_reply_ids`، استخراج لینک‌ها/هشتگ‌ها و پشتیبانی از `--dry-run` در `scripts/run_sync.py`.
7. **Verification Checkpoint:** اجرای `python -m scripts.run_sync --years 2025 --text-only --limit 50` و اطمینان از ذخیرهٔ ۵۰ پیام در SQLite و قابل جستجو بودن آن‌ها در Qdrant (شامل کوئری‌های کلیدواژه‌ای فارسی نرمال‌سازی‌شده).

---

## فاز ۲: استخراج‌گرهای جامع Multimodal و وب
**هدف:** غنی‌سازی پیام‌ها با کانتکست عمیق از URLهای خارجی و تمامی پیوست‌های رسانه‌ای و اسناد تلگرام به صورت ایمن و Idempotent.

1. پیاده‌سازی `backend/app/utils/security.py` (لیست مسدودسازی SSRF برای IPهای خصوصی/loopback/metadata و کنترل‌های Zip Bomb / Path Traversal) و `backend/app/utils/retry.py` (Exponential Backoff + Jitter برای خطاهای 429/5xx).
2. پیاده‌سازی `backend/app/ingestion/web_extractor.py`:
   - مخازن GitHub (دریافت متادیتای مخزن + `README.md`).
   - لینک‌های YouTube (دریافت عنوان + رونویس، با عبور امن در صورت بلاک شدن IP).
   - مقالات و مستندات عمومی با `httpx` + `trafilatura` همراه با بررسی SSRF، کنترل همزمانی Semaphore (`MAX_CONCURRENT_EXTRACTIONS`) و کش SQLite.
3. پیاده‌سازی `backend/app/ingestion/media_extractor.py`:
   - ساخت آدرس کامل فایل از فیلد `media_domain` (`https://media.dvtw.ir/`).
   - تصاویر (`photo`, `image/*`) -> Gemini Vision OCR + خلاصهٔ فنی.
   - صوت و ویس (`voice_message`, `audio/*`) -> Gemini Files API (با حذف فایل پس از استخراج) -> رونویسی و خلاصه‌سازی.
   - ویدیو و انیمیشن (`video_file`, `animation`, `video/*`) -> Gemini Files API (سقف `MAX_MEDIA_SIZE_MB=50` و حذف پس از پردازش) -> استخراج Multimodal.
   - اسناد (`application/pdf` با PyMuPDF + fallback به Vision؛ فایل‌های متنی/کد؛ بازبینی امن آرشیوهای `.zip`/`.tar.gz`).
   - نظرسنجی‌ها (سؤال و نتایج آرای `poll`).
4. یکپارچه‌سازی Extractorها در `backend/app/ingestion/pipeline.py` همراه با Parent-Child Semantic Chunking و ثبت لاگ برآورد هزینه.
5. **Verification Checkpoint:** تست Ingestion روی ۲۰ پیام متنوع شامل تصویر، لینک وب، PDF و Poll؛ بررسی `MediaCache` و `UrlCache` در SQLite برای اطمینان از استخراج غنی، عدم توقف روی لینک‌های خراب/403 و باقی نماندن فایل موقت روی Gemini Files API.

---

## فاز ۳: موتور اصلی RAG، اندپوینت‌های FastAPI و هارنس ارزیابی
**هدف:** ساخت بازیابی ترکیبی مکالمه‌محور، Reranking، گیت امتناع، تولید پاسخ مستند، استریم API و ارزیابی خودکار.

1. پیاده‌سازی `backend/app/rag/query_analyzer.py` (استفاده از `chat_history` برای بازنویسی سؤالات پیگیری به کوئری مستقل، استخراج فیلترهای سال/محتوا و تولید کوئری‌های فارسی نرمال‌سازی‌شده + انگلیسی).
2. پیاده‌سازی `backend/app/rag/retriever.py` (جستجوی Hybrid RRF در Qdrant + Reranker با Jina/Cohere/LLM + اعمال وزن سبک `reaction_score` + Deduplication در سطح پست + گیت امتناع `RERANK_MIN_SCORE`).
3. پیاده‌سازی `backend/app/rag/generator.py` (پرامپت مستند فارسی با ایزوله‌سازی Indirect Prompt Injection، ارجاعات `[Post #ID]`، بررسی لیست سفید `[Post #ID]` پس از تولید، پرهیز از تکرار کلیشه‌ای معرفی کانال در هر پیام و ساخت Payload ساختاریافتهٔ منابع).
4. پیاده‌سازی مسیرهای FastAPI (`routes_chat.py`, `routes_posts.py`, `routes_admin.py` و `/health`) شامل استریم SSE (`/api/v1/chat/stream`) و لاگ ساختاریافتهٔ تاخیر و مصرف توکن.
5. ساخت `backend/eval/golden_dataset.json` (۳۰ تا ۵۰ سؤال منتخب از متن، OCR، وب، صوت/ویدیو، مکالمهٔ چندمرحله‌ای و موارد خارج از آرشیو) و `backend/eval/run_eval.py`.
6. **Verification Checkpoint:**
   - پرسش از `/api/v1/chat` با سؤالاتی که پاسخشان فقط داخل تصویر یا صفحهٔ وب لینک‌شده است، به همراه یک سؤال پیگیری و یک سؤال خارج از آرشیو؛ بررسی دقت پاسخ فارسی، امتناع صحیح و لینک‌های معتبر `t.me/DevTwitter/<id>`.
   - اجرای `python -m eval.run_eval` و تایید `Recall@5 >= 0.85` و `Citation Accuracy == 1.00`.

---

## فاز ۴: وب‌اپلیکیشن Next.js (رابط RTL)
**هدف:** ساخت رابط کاربری وب فارسی، واکنش‌گرا و دارای بخش اختصاصی معرفی کانال DevTwitter.

1. مقداردهی اولیهٔ Next.js 15 + TypeScript + Tailwind CSS در `frontend/` با فونت `Vazirmatn` و چیدمان RTL (`<html lang="fa" dir="rtl">`).
2. کپی [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg) به `frontend/public/images/devtwitter-logo.jpg` و ساخت کامپوننت `ChannelAttributionCard.tsx` (در Sidebar/Footer) برای نمایش لوگوی DevTwitter، نام کانال و لینک‌های `https://t.me/DevTwitter` و `https://github.com/DevTwitter/devtwitter-data`.
3. ساخت `ChatWindow.tsx` و `MessageBubble.tsx` با پشتیبانی از استریم توکن‌های SSE، ارسال `chat_history` چندمرحله‌ای، جداول Markdown و بلوک‌های کد دوجهته (`dir="auto"`) با Syntax Highlighting.
4. ساخت `SourceCard.tsx` برای نمایش متادیتای پست تلگرام، برچسب‌ها (`متن`, `تصویر`, `لینک وب`, `فایل`, `صوت/ویدیو`)، پیش‌نمایش کانتکست استخراج‌شده و لینک‌های خارجی.
5. ساخت `FilterSidebar.tsx` برای فیلتر بر اساس سال (`2020–2026+`) و نوع محتوا به همراه نمایش آمار آرشیو از `/api/v1/stats`.
6. **Verification Checkpoint:** اجرای هم‌زمان Backend و Frontend به صورت محلی و بررسی کامل استریم چت، سؤالات پیگیری، رندر کدها، فیلترها، لینک منابع و کارت معرفی DevTwitter.

---

## فاز ۵: اتصال Telegram Bot و استقرار با Docker
**هدف:** اتصال بات تلگرام از طریق HTTP API و بسته‌بندی کامل استک چندسرویسه با Qdrant Server Mode.

1. پیاده‌سازی `backend/app/bot/bot.py` و `handlers.py` با `aiogram` v3:
   - دستورهای `/start`، `/about` (معرفی `@DevTwitter` و `DevTwitter/devtwitter-data`)، `/help`، `/year <YYYY>`، `/stats` و دستور ادمین `/sync`.
   - پرسش‌وپاسخ مستقیم از طریق فراخوانی HTTP به FastAPI (`BACKEND_API_URL`) با حافظهٔ `session_id` هر چت، قالب‌بندی در Telegram HTML/MarkdownV2 (بدون تکرار کلیشهٔ منبع در هر پاسخ) و دکمه‌های Inline Keyboard برای لینک به هر پست (`پست #8250 در کانال`).
2. ساخت `docker-compose.yml` (شامل سرویس مستقل `qdrant` و سرویس‌های `backend`، `bot` و `frontend`)، `backend/Dockerfile`، `frontend/Dockerfile` و `README.md` شفاف با دستورالعمل راه‌اندازی.
3. **Verification Checkpoint:** اجرای کل استک با `docker-compose up --build` و اطمینان از کارکرد هم‌زمان Web UI و Telegram Bot روی Qdrant Server و SQLite (WAL) بدون هیچ خطای قفل شدن دیتابیس.

</div>
