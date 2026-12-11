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

## ۲. پایپ‌لاین جامع Ingestion و Caching

</div>

<div dir="ltr">

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef check fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef ext fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef out fill:#065f46,stroke:#34d399,color:#ecfdf5

    GH["GitHub {YEAR}.json (SHA & ID diff)"]:::src --> HASH{"raw_hash changed?"}:::check
    HASH -->|"No"| SKIP["Skip (Idempotent)"]:::out
    HASH -->|"Yes"| B1["Rich Text + Persian Normalizer"]:::ext
    HASH -->|"Yes"| B2["Web/GitHub/YouTube + SSRF Guard -> UrlCache"]:::ext
    HASH -->|"Yes"| B3["Image/Audio/Video/PDF/ZIP + Files API -> MediaCache"]:::ext
    HASH -->|"Yes"| B4["Bidirectional Replies & Polls"]:::ext
    B1 & B2 & B3 & B4 --> CHUNK["Parent-Child Semantic Chunking + Header Prefix"]:::ext
    CHUNK --> VEC["Dense (gemini-embedding-001) + Sparse (BM25)"]:::ext
    VEC --> QD["Upsert to Qdrant + Save Posts in SQLite"]:::out
```

</div>

<div dir="rtl">

> [!WARNING]
> **قوانین امنیت و پاکسازی منابع:**
> - **محافظت SSRF:** پیش از دریافت URLهای خارجی، IPهای خصوصی، loopback، link-local و cloud metadata مسدود می‌شوند.
> - **امنیت آرشیوها:** اعمال بررسی Path Traversal (`..`)، سقف حجم بازشده (`10MB`) و حداکثر تعداد فایل (`200`) روی `.zip` / `.tar.gz`.
> - **پاکسازی Gemini Files API:** حذف بلافاصلهٔ فایل‌های صوتی/ویدیویی موقت پس از اتمام استخراج.

---

## ۳. اسکیمای خام JSON تلگرام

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

## ۴. استخراج‌گرهای جامع محتوا (تمام انواع داده)
هر رکورد با `type == "message"` به یک سند `EnrichedPost` تبدیل می‌شود:

| نوع / فیلد منبع | قانون تشخیص | استراتژی استخراج و خروجی |
| :--- | :--- | :--- |
| **Rich Text & Entities** | `text` / `text_entities` | بازسازی Markdown (`pre`, `code`, `text_link`)، جمع‌آوری URLها و `#hashtag`ها و تولید `normalized_text` با `utils/persian.py` برای BM25. |
| **Bidirectional Reply Threads** | `reply_to_message_id != null` | **فرزند به والد:** افزودن `[Reply to Post #ID: <parent_snippet>]`.<br>**والد به فرزند:** به‌روزرسانی `child_reply_ids` و افزودن `correction_notes` روی پست والد. |
| **External Web URLs** | لینک‌های `http(s)` (غیر از `t.me/DevTwitter`) | بررسی SSRF -> GitHub API (`README.md` + متادیتا)، رونویس YouTube (عبور امن در صورت بلاک IP) یا `httpx` + `trafilatura` (timeout 15s، حداکثر ۲۰ هزار کاراکتر، کش با SHA-256). |
| **Images** | `photo` یا `image/*` | دانلود از `media_domain + path` (رد کردن تصاویر بسیار کوچک/تزئینی). Gemini Flash Vision OCR (متن/کد/خطا) + خلاصهٔ فنی. |
| **Audio & Voice** | `voice_message`, `audio_file`, `audio/*` | دانلود تا `MAX_MEDIA_SIZE_MB=50`. آپلود با Gemini Files API (حذف پس از استخراج) جهت رونویسی دقیق FA/EN + نکات کلیدی. |
| **Video & Animations** | `video_file`, `animation`, `video/*` | دانلود تا `MAX_MEDIA_SIZE_MB=50`. استفاده از Gemini Files API (حذف پس از استخراج) برای رونویسی صدا و توصیف دموی بصری. |
| **Documents & Archives** | `file` (`application/pdf`, `text/*`, `.zip`, ...) | PDF با PyMuPDF (`fitz`) و fallback به Vision در صورت `< 50` کاراکتر/صفحه؛ رمزگشایی UTF-8 برای کد/متن؛ بازبینی امن `.zip`/`.tar.gz` (`README*` و فایل‌های کانفیگ). |
| **Polls & Stickers** | `poll`, `sticker` | قالب‌بندی سؤال، گزینه‌ها و آرا در Markdown؛ استخراج `sticker_emoji` به عنوان متادیتای سبک. |

---

## ۵. اسکیمای استاندارد (`EnrichedPost`)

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
    reaction_score: int              # Sum of reaction counts (ranking boost signal)

    # Extracted Text Layers
    clean_text: str                  # Reconstructed Telegram message Markdown
    normalized_text: str             # Persian-normalized text for BM25 indexing
    reply_context: str | None        # Summary of parent message if reply
    correction_notes: list[str] = [] # Brief summaries of child correction replies
    media_extractions: list[dict]    # [{type, filename, ocr_or_transcript, summary}]
    web_extractions: list[dict]      # [{url, title, extracted_markdown, status}]
    poll_text: str | None

    # Tracking & Caching
    raw_hash: str                    # SHA256 of raw message JSON to detect edits
    updated_at: datetime
```

</div>

<div dir="rtl">

</details>

---

## ۶. اسکیمای حافظهٔ مکالمه (SQLite)

| جدول | ستون‌ها | کاربرد |
| :--- | :--- | :--- |
| **`ChatSession`** | `session_id` (PK, UUID یا `tg_<chat_id>`)، `channel` (`web` \| `telegram`)، `active_year_filter`، `created_at`، `updated_at` | نگهداری نشست‌های چندمرحله‌ای و فیلتر فعال کاربر |
| **`ChatMessage`** | `id` (PK)، `session_id` (FK)، `role` (`user` \| `assistant`)، `content`، `cited_post_ids` (`JSON list[int]`)، `created_at` | ذخیرهٔ پیام‌های گفتگو برای بازنویسی کوئری |

</div>
