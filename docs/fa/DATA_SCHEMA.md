<p align="center">
  <a href="../DATA_SCHEMA.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="DATA_SCHEMA.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../../README.fa.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <strong>🗄️ Data Schema</strong> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

<div dir="rtl">

# اسکیمای داده و مشخصات استخراج جامع محتوا

## ۱. ساختار مخزن منبع (Source Repository Structure)

- **GitHub Repo:** `https://github.com/DevTwitter/devtwitter-data`
- **الگوی فایل خام:** `https://raw.githubusercontent.com/DevTwitter/devtwitter-data/refs/heads/main/{YEAR}.json` (کشف پویا از طریق `https://api.github.com/repos/DevTwitter/devtwitter-data/contents/`).
- **آدرس پایهٔ مدیا:** به صورت پویا از فیلد `"media_domain"` (`https://media.dvtw.ir/`) خوانده می‌شود. آدرس کامل فایل = `urljoin(media_domain, relative_path)`.
- **لوگوی رسمی کانال:** [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg).

---

## ۲. پایپ‌لاین جامع Ingestion، Offline GPU Backfill و Caching

فرآیند Ingestion (`scripts/run_sync.py`) از `--dry-run` (گزارش کامل موجودی مدیا: تعداد، مجموع MB به تفکیک نوع، **تعداد فیلترشده در برابر قابل پردازش** و هزینهٔ تخمینی API)، `--years`، `--tiers` (مثلاً `--tiers text,web` برای Backfill بدون هزینه، و همچنین `image`، `audio`، `video` و `file`)، `--limit`، `--verify-query`، `--web-concurrency` و `--reindex` (چانک و upsert مجدد در Qdrant با حفظ استخراج‌های کش‌شده) پشتیبانی می‌کند.

</div>

<div dir="ltr">

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef check fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef ext fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef out fill:#065f46,stroke:#34d399,color:#ecfdf5

    GH["GitHub {YEAR}.json (SHA & ID diff)"]:::src --> HASH{"raw_hash changed OR is_dirty?"}:::check
    HASH -->|"No"| SKIP["Skip (Idempotent)"]:::out
    HASH -->|"Yes"| B1["Rich Text + Persian Normalizer (ZWNJ->space for BM25)"]:::ext
    HASH -->|"Yes"| B2["Web/GitHub/YouTube + SSRF Hop Guard -> UrlCache"]:::ext
    HASH -->|"Yes"| B3["Smart Media Filter + Online API / Offline GPU MediaCache"]:::ext
    HASH -->|"Yes"| B4["Reply Thread (Mark Parent is_dirty=True) & Polls"]:::ext
    B1 & B2 & B3 & B4 --> CHUNK["Post-to-Chunk Hierarchy + Contextual Header"]:::ext
    CHUNK --> VEC["Local fastembed Dense (passage_embed, E5-Large) + BM25 (no Header)"]:::ext
    VEC --> DEL["Delete Stale Qdrant Points by message_id"]:::ext
    DEL --> QD["Upsert uuid5 Points to devtwitter_multilingual_e5_large + Batched SQLite Commit"]:::out
```

</div>

<div dir="rtl">

> [!WARNING]
> **قوانین امنیت، همزمانی و پاکسازی منابع:**
>
> - **محافظت ریدایرکت SSRF:** درخواست‌ها با `follow_redirects=False` ارسال شوند، فقط پروتکل `http`/`https` مجاز باشد و هر هاپ `Location` در ریدایرکت به صورت دستی در برابر IPهای خصوصی، loopback، link-local و cloud metadata بررسی شود.
> - **امنیت آرشیوها:** اعمال بررسی Path Traversal (`..`)، سقف حجم بازشده (`10MB`) و حداکثر تعداد فایل (`200`) روی `.zip` / `.tar.gz`.
> - **پاکسازی Gemini Files API:** در صورت فعال بودن آپلود خام ویدیو/صوت، فایل‌های موقت بلافاصله پس از استخراج حذف شوند.
> - **انضباط SQLite WAL:** تراکنش‌های نوشتن Ingestion کوتاه و دسته‌ای (Batched) باشند تا با چت زنده تداخل `busy_timeout` ایجاد نکنند؛ SQLite WAL باید حتماً روی دیسک محلی (هرگز NFS/شبکه) قرار گیرد.

---

## ۳. فرآیند Offline GPU و Backfill کامل Colab (`media_cache_io.py`، `colab_full_backfill.ipynb` و `colab_offline_media_gpu.ipynb`)

برای پردازش آرشیو کامل بدون تمام شدن سهمیهٔ رایگان APIها:

۰. **Backfill کامل ۶ ساله متن/وب بدون هزینه (`notebooks/colab_full_backfill.ipynb`):** اجرای `--tiers text,web` به‌صورت سال‌به‌سال (`2020–2025`، **۱۰٬۰۵۰ پست** و **۴٬۲۹۸ مقالهٔ وب** -> **۱۴٬۰۴۰ نقطه در Qdrant**) روی GPU رایگان Colab T4 (`fastembed-gpu`) با ذخیرهٔ خودکار checkpoint روی Google Drive و بازیابی محلی از طریق `backend/scripts/restore_from_colab.py`.
۱. **خروجی گرفتن از موارد در انتظار:** دستور `python -m scripts.media_cache_io --export-pending media_manifest.jsonl` فایل‌های JSON سالانهٔ GitHub را بررسی کرده (با فیلتر اختیاری `--years`)، پیش‌فیلترهای هوشمند را اعمال می‌کند و مواردی را که `content_hash` آن‌ها هنوز در جدول `media_cache` نیست خروجی می‌گیرد. هر خط JSONL شامل این فیلدهاست:

</div>

<div dir="ltr">

```json
{"message_id": 8255, "media_url": "https://media.dvtw.ir/photos/...", "media_path": "photos/...", "media_type": "photo", "content_hash": "sha256...", "caption_length": 42}
```

</div>

<div dir="rtl">

۲. **پردازش آفلاین روی GPU (Kaggle / Colab):** اسکریپت `scripts/offline_media_worker.py` (همراه با نوت‌بوک `notebooks/colab_offline_media_gpu.ipynb`) فایل `media_manifest.jsonl` را خوانده، `faster-whisper` (`large-v3-turbo`) را روی ویس/صوت و تراک صوتی استخراج‌شده با `ffmpeg`، و `Qwen2.5-VL-7B-Instruct` (4-bit) را روی تصاویر (`photo`/`image`؛ نمونه‌برداری فریم کلیدی ویدیو `fps=1/10 -vframes 3` در `media_extractor.py` آنلاین انجام می‌شود) اجرا کرده و `media_cache.jsonl` را (شامل `"message_id"` که برای اتصال به `posts.media_extractions` و تنظیم `is_dirty=True` ضروری است) تولید می‌کند:

</div>

<div dir="ltr">

```json
{"message_id": 8255, "content_hash": "sha256...", "media_path": "photos/...", "media_type": "photo", "ocr_or_transcript": "...", "summary": "...", "status": "ok", "error_reason": null}
```

</div>

<div dir="rtl">

۳. **وارد کردن به کش و علامت‌گذاری `is_dirty`:** دستور `python -m scripts.media_cache_io --import-cache media_cache.jsonl` رکوردها را اعتبارسنجی و به صورت Idempotent در `media_cache` ذخیره کرده و پست‌های متاثر را `is_dirty=True` می‌کند تا `run_sync.py` آن‌ها را به صورت محلی و بدون هزینهٔ API دوباره چانک و در Qdrant ایندکس کند.

---

## ۴. اسکیمای خام JSON تلگرام

<details>
<summary><strong>برای مشاهدهٔ ساختار کامل پیام‌های {YEAR}.json کلیک کنید</strong></summary>

</div>

<div dir="ltr">

```json
{
  "name": "DevTwitter | توییت برنامه نویسی",
  "media_domain": "https://media.dvtw.ir/",
  "messages": [
    {
      "id": 8250,
      "type": "message",
      "date": "2025-01-01T11:11:27",
      "date_unixtime": "1735717287",
      "edited": "2025-01-01T11:15:00",
      "from": "DevTwitter | توییت برنامه نویسی",
      "from_id": "channel1377200663",
      "reply_to_message_id": 8245,
      "forwarded_from": "Optional Source Name",
      "text": [
        "Plain string ",
        { "type": "link", "text": "https://example.com" },
        { "type": "text_link", "text": "Anchor", "href": "https://example.com" },
        { "type": "pre", "text": "console.log('hi')", "language": "js" }
      ],
      "text_entities": [ ... ],
      "photo": "photos/photo_123@01-01-2025_11-11-27.jpg",
      "file": "files/doc_456.pdf",
      "media_type": "video_file | voice_message | audio_file | animation | sticker",
      "mime_type": "application/pdf | video/mp4 | audio/ogg | ...",
      "file_name": "original_name.pdf",
      "poll": {
        "question": "Poll title",
        "closed": true,
        "total_voters": 420,
        "answers": [{ "text": "Option A", "voters": 300 }]
      },
      "reactions": [{ "emoji": "🔥", "count": 45 }]
    }
  ]
}
```

</div>

<div dir="rtl">

</details>

---

## ۵. استخراج‌گرهای جامع محتوا و فیلترینگ هوشمند مدیا

هر رکورد با `type == "message"` به یک سند `EnrichedPost` تبدیل می‌شود:

| نوع / فیلد منبع | قانون تشخیص | استراتژی استخراج و خروجی |
| :--- | :--- | :--- |
| **Rich Text & Entities** | `text` / `text_entities` | بازسازی Markdown نمایشی (`clean_text`)، جمع‌آوری URLها و `#hashtag`ها و تولید `normalized_text` آمادهٔ BM25 با `utils/persian.py` (تبدیل ZWNJ به فاصله، یکسان‌سازی حروف و اعداد و حفظ شناسه‌های انگلیسی مثل `useEffect` و `--max-old-space-size`). |
| **Reply Threads** | `reply_to_message_id != null` | **فرزند به والد:** افزودن `[Reply to Post #ID: <parent_snippet>]`.<br>**والد به فرزند:** به‌روزرسانی `child_reply_ids`، افزودن `correction_notes` و تنظیم `is_dirty=True` روی پست والد در SQLite تا حتی با ثابت ماندن `raw_hash` دوباره ایندکس شود. |
| **External Web URLs** | لینک‌های `http(s)` (غیر از `t.me/DevTwitter`) | `follow_redirects=False` + بررسی SSRF هر هاپ (`http`/`https`) -> GitHub API (`README.md` + متادیتا)، رونویس YouTube (عبور امن در صورت بلاک IP) یا `httpx` + `trafilatura` (timeout 15s، حداکثر ۲۰ هزار کاراکتر، کش با SHA-256). |
| **Images** | `photo` یا `image/*` | **فیلتر هوشمند:** اولویت با تصاویر دارای کپشن کوتاه (`<= IMAGE_OCR_MAX_CAPTION_CHARS`) یا بدون لینک مقالهٔ خارجی؛ رد کردن تصاویر بسیار کوچک (`< 3KB`) و بنرهای خبری با کپشن بلند (`SKIP_BANNER_IMAGES_WITH_LINKS=true`). استخراج OCR و خلاصهٔ فنی از `MediaCache` آفلاین یا Gemini Flash Vision. |
| **Audio & Voice** | `voice_message`, `audio_file`, `audio/*` | دانلود تا `MAX_MEDIA_SIZE_MB=50` (کنترل‌شده با `--tiers`). رونویسی با `faster-whisper` آفلاین (`MediaCache`) یا Groq Whisper (`whisper-large-v3-turbo`) / Gemini Flash برای پست‌های جدید. |
| **Video & Animations** | `video_file`, `animation`, `video/*` | **فیلتر هوشمند:** رد کردن `animation` (GIFها) به صورت پیش‌فرض (`SKIP_ANIMATIONS=true`). برای `video_file`، حالت پیش‌فرض `VIDEO_EXTRACT_MODE=audio_keyframes` (رونویسی تراک صوتی `ffmpeg` + ۲–۳ فریم کلیدی) به جای آپلود خام ۵۰ مگابایتی، مگر اینکه صراحتاً فعال شود. |
| **Documents & Archives** | `file` (`application/pdf`, `text/*`, `.zip`, ...) | PDF با PyMuPDF (`pymupdf`) و fallback به Vision در صورت `< 50` کاراکتر/صفحه؛ رمزگشایی UTF-8 برای کد/متن؛ بازبینی امن `.zip`/`.tar.gz` (`README*` و فایل‌های کانفیگ). |
| **Polls & Stickers** | `poll`, `sticker` | قالب‌بندی سؤال، گزینه‌ها و آرا در Markdown؛ صرف‌نظر از پردازش سنگین روی `sticker` و نگهداری `sticker_emoji` به عنوان متادیتای سبک. |

---

## ۶. اسکیمای استاندارد (`EnrichedPost`) و هویت در Qdrant

- **نام کالکشن Qdrant:** نسخهٔ مدل Embedding در نام کالکشن درج می‌شود (`QDRANT_COLLECTION_NAME=devtwitter_multilingual_e5_large`) تا ارتقای مدل با Re-index تمیز همراه باشد.
- **شناسه‌های قطعی و پاکسازی:** شناسهٔ هر نقطه به صورت `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` ساخته می‌شود. پیش از upsert چانک‌های یک پست ویرایش‌شده یا `is_dirty` (یا هنگام حذف)، تمام نقاط قبلی آن `message_id` از Qdrant حذف می‌شوند.

<details>
<summary><strong>برای مشاهدهٔ مدل Pydantic v2 کامل EnrichedPost کلیک کنید</strong></summary>

</div>

<div dir="ltr">

```python
class EnrichedPost(BaseModel):
    message_id: int                  # Primary key (e.g., 8250)
    year: int                        # Derived from date (e.g., 2025)
    date_iso: str                    # "2025-01-01T11:11:27"
    date_unixtime: int               # 1735717287
    telegram_url: str                # "https://t.me/DevTwitter/8250"
    reply_to_message_id: int | None
    child_reply_ids: list[int] = []  # Follow-up replies/corrections pointing here
    forwarded_from: str | None
    hashtags: list[str]
    external_urls: list[str]
    content_types: list[str]         # e.g., ["text", "link", "photo", "pdf", "poll"]
    reaction_score: int              # Raw reaction sum (normalized via log1p at rank time)

    # Extracted Text Layers
    clean_text: str                  # Reconstructed display Markdown (preserves ZWNJ)
    normalized_text: str             # BM25-ready text (ZWNJ -> space, no contextual header)
    reply_context: str | None        # Summary of parent message if reply
    correction_notes: list[str] = [] # Brief summaries of child correction replies
    media_extractions: list[dict]    # [{type, filename, ocr_or_transcript, summary, status}]
    web_extractions: list[dict]      # [{url, title, extracted_markdown, status}]
    poll_text: str | None

    # Tracking & Caching
    raw_hash: str                    # SHA256 of raw message JSON to detect edits
    is_dirty: bool = False           # Set True when child reply or MediaCache import updates post
    updated_at: datetime
```

</div>

<div dir="rtl">

</details>

---

## ۷. اسکیمای حافظهٔ مکالمه و جداول پایدار (SQLite — منبع واحد حقیقت سمت سرور)

تاریخچهٔ گفتگو **صرفاً در سمت سرور** در SQLite نگهداری و بارگذاری می‌شود (پنجرهٔ لغزان `MAX_HISTORY_TURNS=8`؛ جداول شامل `posts` به همراه `extraction_status`، `url_cache`، `media_cache`، `sync_state`، `chat_sessions`، `chat_messages` با `ON DELETE CASCADE` و `daily_quotas`) و کلاینت‌های عمومی هرگز `chat_history` را در بدنهٔ درخواست ارسال نمی‌کنند.

| جدول (مدل) | ستون‌ها | کاربرد |
| :--- | :--- | :--- |
| **`chat_sessions`** (`ChatSession`) | `session_id` (PK: `UUIDv4` برای وب، `tg_<chat_id>` محافظت‌شده با `X-Bot-Secret` برای تلگرام)، `channel` (`web` \| `telegram`)، `active_year_filter`، `created_at`، `updated_at` | جداسازی نشست‌های وب و تلگرام؛ مسدودسازی دسترسی عمومی به شناسه‌های `tg_*` |
| **`chat_messages`** (`ChatMessage`) | `id` (PK)، `session_id` (FK `ON DELETE CASCADE`)، `role` (`user` \| `assistant`)، `content` (متن **پاکسازی‌شده** پس از بررسی ارجاعات)، `cited_post_ids` (`JSON list[int]`)، `created_at` | ذخیرهٔ نوبت‌های تاییدشده برای Whitelist نوبت‌های پیگیری و بازنویسی کوئری |
| **`daily_quotas`** (`DailyQuota`) | `quota_key` (PK: هش SHA-256 از IP کلاینت یا `tg_<chat_id>` + تاریخ UTC `YYYY-MM-DD`)، `used_count`، `updated_at` | اعمال سقف سهمیهٔ رایگان روزانه (`DEFAULT_DAILY_FREE_QUOTA`) سمت سرور به ازای IP (وب) یا چت (تلگرام)، معاف با `X-Admin-Key` یا کلید شخصی موقت BYOK `X-Gemini-Api-Key` |

</div>
