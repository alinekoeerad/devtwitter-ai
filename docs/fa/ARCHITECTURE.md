<p align="center">
  <a href="../ARCHITECTURE.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="ARCHITECTURE.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-2563eb?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<div dir="rtl">

# معماری سیستم و طراحی پایپ‌لاین RAG

## ۱. نمای کلی معماری (High-Level Architecture)
این سیستم از یک معماری سرویس‌محور و جداشده (Decoupled) پیروی می‌کند که محور آن یک **FastAPI Core Backend** واحد است و هم **Next.js Web UI** و هم **Telegram Bot** را از طریق HTTP تغذیه می‌کند. در استقرارهای چندپروسه‌ای و Docker، دیتابیس برداری **Qdrant در حالت Server Mode** و **SQLite در حالت WAL Mode** اجرا می‌شوند تا پردازش‌های هم‌زمان Ingestion و سرویس‌دهی دچار تداخل File Lock نشوند.

</div>

<div dir="ltr">

```text
+-----------------------+       +---------------------------+
| GitHub Data Repo      |       | Media CDN                 |
| DevTwitter/devtwitter |       | https://media.dvtw.ir/    |
+-----------+-----------+       +-------------+-------------+
            |                                 |
            v                                 v
+-----------------------------------------------------------+
|             Ingestion & Multimodal Worker                 |
|  - GitHub Sync (SHA & message_id diffing, --dry-run)      |
|  - Universal Extractors (Text, Web, Vision, Audio, Docs)  |
|  - Persian Normalizer + SSRF / Archive Security Guards    |
|  - SQLite Cache (WAL Mode, Deduplication & Idempotency)   |
+-----------------------------+-----------------------------+
                              |
                              v
+-----------------------------------------------------------+
|               Qdrant Vector & Hybrid Store                |
|  - Server Mode (Docker/HTTP) for concurrent access        |
|  - Dense Embeddings + Normalized Sparse BM25 Vectors      |
|  - Rich Metadata Payloads (year, date, types, urls,       |
|    reaction_score, child_reply_ids)                       |
+-----------------------------+-----------------------------+
                              ^
                              |
+-----------------------------------------------------------+
|                  FastAPI Core RAG Engine                  |
|  - Conversational Query Contextualization (chat_history)  |
|  - Query Rewriting (Persian + English) & Filter Extraction|
|  - Hybrid RRF Retrieval + Reranking + Reaction Boost      |
|  - Abstention Gate + Grounded LLM Synthesis (SSE)         |
|  - Post-Generation Citation Verification & Tracing        |
+--------------+-----------------------------+--------------+
               | HTTP / SSE                  | HTTP API
               v                             v
+------------------------------+ +--------------------------+
| Next.js Web Application      | | Telegram Bot (aiogram)   |
| - Persian RTL + Auto LTR     | | - Calls FastAPI via HTTP |
| - Channel Attribution Card   | | - Inline Citation Links  |
| - Filters & Source Cards     | | - Per-Chat Memory        |
+------------------------------+ +--------------------------+
```

</div>

<div dir="rtl">

---

## ۲. لایهٔ نرمال‌سازی متن فارسی (Persian Text Normalization)
مدل پیش‌فرض `Qdrant/bm25` در `fastembed` قواعد نگارشی زبان فارسی را به صورت بومی یکسان‌سازی نمی‌کند. یک نرمال‌ساز قطعی (`backend/app/utils/persian.py`) باید دقیقاً به شکل یکسان هم در **زمان Index** (پیش از بردارسازی Sparse) و هم در **زمان Query** (پیش از جستجوی Sparse) اجرا شود:
1. یکسان‌سازی حروف عربی و فارسی (`ك` به `ک`، `ي` به `ی`، `ة` به `ه`).
2. نرمال‌سازی نیم‌فاصله (ZWNJ) و حذف کاراکترهای کنترلی اضافی.
3. تبدیل اعداد فارسی و عربی (`۰-۹`، `٠-٩`) به ارقام انگلیسی (`0-9`) تا شماره‌نسخه‌ها، سال‌ها و کدهای خطا دقیقاً تطبیق داده شوند.
4. دست‌نخورده نگه داشتن شناسه‌های فنی انگلیسی، فلگ‌های CLI و بلوک‌های کد.

---

## ۳. استراتژی Chunking و Indexing
از آنجا که یک پست ممکن است ترکیبی از یک کپشن کوتاه تلگرامی و یک مقالهٔ ۳۰۰۰ کلمه‌ای یا PDF باشد، برش ساده‌لوحانه در سطح پیام جزئیات را حذف می‌کند و برش با اندازهٔ ثابت نیز متادیتا را جدا می‌سازد. راهکار ما **Parent-Child Semantic Chunking** است:

1. **پیشوند هدر متادیتا (Contextual Header Prefix):**
   هر چانک با یک هدر فشرده آغاز می‌شود تا Embeddingها بافت زمانی و موضوعی را حفظ کنند:
   `[Post #8250 | Date: 2025-01-01 | Tags: #nodejs #vite | Sources: Telegram Post, Web Article]`
2. **چانک اصلی پست (Primary Post Chunk):**
   شامل `reply_context` + `clean_text` + `media_extractions` (OCR/رونویس/خلاصه) + `poll_text` + `correction_notes` (در صورت وجود ریپلای اصلاحی). اگر زیر ۱۲۰۰ توکن باشد یکپارچه نگه داشته می‌شود.
3. **اتصال دوطرفهٔ ریپلای و اصلاحیه (Bidirectional Reply Linking):**
   - **فرزند به والد:** اگر `reply_to_message_id` مقدار داشته باشد، خلاصهٔ پست والد (`[Reply to Post #ID: ...]`) به ابتدای متن اضافه می‌شود.
   - **والد به فرزند:** با ثبت یک ریپلای جدید روی پست قدیمی‌تر، شناسهٔ آن در `child_reply_ids` پست والد ثبت و خلاصه‌ای در `correction_notes` درج می‌شود تا جستجو روی پست اصلی نیز اصلاحیه‌های بعدی را نشان دهد.
4. **چانک‌های ثانویهٔ کانتکست عمیق (مقالات وب و اسناد طولانی):**
   صفحات وب استخراج‌شده و فایل‌های PDF طولانی با Recursive Markdown Header/Paragraph Splitting (`chunk_size=1000` توکن، `chunk_overlap=150` توکن) تقسیم می‌شوند و متادیتای پست والد (`message_id`, `date_unixtime`, `telegram_url`, `reaction_score`, `source_url` / `file_name`) را به ارث می‌برند.
5. **نمایش برداری در Qdrant:**
   - **Dense Vector:** مدل چندزبانهٔ `gemini-embedding-001` (یا مدل سازگار با OpenAI از طریق `.env`) برای تطبیق معنایی فارسی و انگلیسی.
   - **Sparse Vector:** الگوریتم BM25 (`fastembed` `Qdrant/bm25`) روی متن **نرمال‌سازی‌شدهٔ فارسی** برای تطبیق دقیق نام کتابخانه‌ها، پیام‌های خطا، فلگ‌ها و کلیدواژه‌های فارسی.

---

## ۴. پایپ‌لاین بازیابی و تولید در زمان کوئری (Query-Time Pipeline)

1. **زمینه‌سازی مکالمه و تحلیل کوئری (Fast LLM Call):**
   - در صورت ارسال `chat_history`، سؤالات پیگیری را به یک کوئری مستقل (Standalone Query) بازنویسی می‌کند.
   - فیلترهای زمانی و محتوایی ضمنی را استخراج می‌کند (مثلاً *«در سال ۲۰۲۴»* -> `year == 2024`).
   - ۲ نوع کوئری تولید می‌کند: کوئری فارسی نرمال‌سازی‌شده + ترجمهٔ فنی انگلیسی، تا بازیابی میان‌زبانی (Cross-Lingual Recall) بین کپشن‌های فارسی و مقالات انگلیسی به حداکثر برسد.
2. **Hybrid Retrieval:**
   - اجرای جستجو در Qdrant با Reciprocal Rank Fusion (RRF) روی بردارهای Dense (کوئری فارسی + انگلیسی) و Sparse (BM25 نرمال‌سازی‌شده) همراه با اعمال فیلترهای متادیتا (`year`, `content_types`, `hashtags`) و دریافت ۲۵ کاندیدای برتر.
3. **Reranking، ترکیب سیگنال‌ها و Deduplication:**
   - عبور ۲۵ کاندیدا از یک Cross-Encoder چندزبانه (`jina-reranker-v2-base-multilingual` یا `cohere rerank-v3.5` با fallback به LLM) و انتخاب ۶ تا ۸ چانک برتر.
   - اعمال وزن سبک نرمال‌سازی‌شدهٔ `reaction_score` (`REACTION_BOOST_WEIGHT` با پیش‌فرض `0.05`) برای اولویت‌دهی ملایم به پست‌های محبوب‌تر بدون غلبه بر مرتبط بودن معنایی.
   - محدود کردن تعداد چانک‌ها از هر `message_id` به حداکثر ۲ چانک برای حفظ تنوع منابع.
4. **گیت امتناع (Abstention Gate):**
   - اگر هیچ کاندیدایی باقی نماند یا امتیاز برترین نتیجه از `RERANK_MIN_SCORE` (پیش‌فرض `0.25`) کمتر باشد، تولید پاسخ متوقف شده و پیام محترمانهٔ فارسی مبنی بر نبود اطلاعات معتبر در آرشیو برگردانده می‌شود.
5. **تولید پاسخ مستند (Streaming) و راستی‌آزمایی ارجاعات:**
   - پرامپت سیستم مدل را ملزم به پاسخ فارسی روان، حفظ اصطلاحات و کدهای انگلیسی، ارجاع درون‌متنی با `[Post #ID]` و **پرهیز از تکرار کلیشهٔ معرفی کانال در هر پیام** می‌کند.
   - **ایزوله‌سازی Indirect Prompt Injection:** متن استخراج‌شده از صفحات وب و READMEها در تگ‌های جداگانه قرار می‌گیرند تا صرفاً به عنوان داده تفسیر شوند نه دستور.
   - **بررسی پس از تولید (Citation Verification):** تمام `[Post #ID]`های خروجی مدل با لیست شناسه‌های بازیابی‌شده تطبیق داده می‌شوند و شناسه‌های نامعتبر حذف می‌گردند.

---

## ۵. قرارداد API در FastAPI
- `POST /api/v1/chat` — خروجی JSON هم‌زمان `{ answer, sources[], query_metadata }`.
  - بدنهٔ درخواست: `{ query: str, session_id?: str, chat_history?: list[{role, content}], filters?: { year?, content_types? } }`.
- `POST /api/v1/chat/stream` — استریم توکن‌ها با Server-Sent Events (SSE) و در پایان ارسال رویداد `sources`.
- `GET /api/v1/posts/{message_id}` — دریافت جزئیات کامل یک پست غنی‌شده برای پیش‌نمایش در UI.
- `POST /api/v1/sync` — اندپوینت محافظت‌شده با `X-Admin-Key` برای همگام‌سازی تدریجی با GitHub.
- `GET /api/v1/stats` — آمار تعداد پست‌های ایندکس‌شده به تفکیک سال، نوع مدیا و زمان آخرین همگام‌سازی.
- `GET /health` — بررسی سلامت اتصال به Qdrant و SQLite.

---

## ۶. مشاهده‌پذیری و ارزیابی (Observability & Evaluation)
- **ردیابی ساختاریافتهٔ پایپ‌لاین:** ثبت زمان هر مرحله (`query_analysis_ms`، `retrieval_ms`، `rerank_ms`، `generation_ms`)، مصرف توکن، امتیاز برتر Reranker، وضعیت Abstention و `message_id`های استنادشده (با قابلیت اتصال اختیاری به Langfuse).
- **هارنس ارزیابی آفلاین:** اسکریپت `backend/eval/run_eval.py` پیش از اعمال تغییرات در پرامپت یا Retrieval، متریک‌های `Recall@5`، `MRR@5`، `Citation Accuracy` و `Abstention Accuracy` را روی `backend/eval/golden_dataset.json` اندازه‌گیری می‌کند.

</div>
