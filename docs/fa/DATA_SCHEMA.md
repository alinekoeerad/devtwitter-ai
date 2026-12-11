<p align="center">
  <a href="../DATA_SCHEMA.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="DATA_SCHEMA.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-2563eb?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<div dir="rtl">

# اسکیمای داده و مشخصات استخراج جامع محتوا

## ۱. ساختار مخزن منبع (Source Repository Structure)
- **GitHub Repo:** `https://github.com/DevTwitter/devtwitter-data`
- **الگوی فایل خام:** `https://raw.githubusercontent.com/DevTwitter/devtwitter-data/refs/heads/main/{YEAR}.json` (کشف پویا فایل‌های `.json` از طریق GitHub Contents API: `https://api.github.com/repos/DevTwitter/devtwitter-data/contents/`).
- **آدرس پایهٔ مدیا (Media Base URL):** به صورت پویا از فیلد ریشهٔ `"media_domain"` در هر فایل JSON خوانده می‌شود (در حال حاضر `"https://media.dvtw.ir/"`). آدرس کامل فایل = `urljoin(media_domain, relative_path)`.
- **لوگوی رسمی کانال:** [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg).

---

## ۲. اسکیمای خام JSON تلگرام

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

---

## ۳. پایپ‌لاین استخراج جامع محتوا (تمام انواع داده)
هر رکورد با `type == "message"` (رکوردهای `type == "service"` نادیده گرفته می‌شوند مگر برای متادیتای پین) از طریق Extractorهای ماژولار به یک سند `EnrichedPost` تبدیل می‌شود:

| نوع / فیلد منبع | قانون تشخیص | استراتژی استخراج و خروجی |
| :--- | :--- | :--- |
| **Rich Text & Entities** | `text` / `text_entities` | بازسازی Markdown تمیز: تبدیل `pre` به بلوک کد (` ```lang `)، `code` به `` `code` ``، `text_link` به `[text](href)` و جمع‌آوری URLهای `link`/`text_link` و `#hashtag`ها در آرایه‌های متادیتا. تولید نسخهٔ نرمال‌سازی‌شدهٔ فارسی (`normalized_text`) برای ایندکس BM25. |
| **Bidirectional Reply Threads** | `reply_to_message_id != null` | **فرزند به والد:** دریافت خلاصهٔ پیام والد از DB و افزودن `[Reply to Post #ID: <parent_snippet>]`.<br>**والد به فرزند:** به‌روزرسانی `child_reply_ids` در پست والد و افزودن خلاصهٔ اصلاحیه در `correction_notes` تا جستجو روی پست اصلی نیز اصلاحیه‌های بعدی را نشان دهد. |
| **External Web URLs** | لینک‌های `http(s)` استخراج‌شده (غیر از `t.me/DevTwitter`) | **محافظت SSRF:** رد کردن IPهای خصوصی، loopback، link-local و metadata پیش از درخواست.<br>۱. **GitHub Repos:** دریافت توضیحات، topicها و `README.md` از GitHub API.<br>۲. **YouTube Links:** دریافت عنوان، توضیحات و رونویس (در صورت بلاک بودن IP، ثبت لاگ و عبور امن).<br>۳. **مقالات و مستندات:** خزش با `httpx` + `trafilatura` (timeout برابر 15s، حداکثر ۲۰,۰۰۰ کاراکتر Markdown تمیز؛ ثبت `status="failed"` در صفحات Cloudflare/403/JS-only). کشینگ بر اساس SHA-256 لینک نرمال‌شده. |
| **Images** | وجود `photo` یا `mime_type` با شروع `image/` | دانلود از `media_domain + path` (رد کردن تصاویر بسیار کوچک/تزئینی زیر آستانهٔ حجمی). ارسال به Multimodal Vision API (Gemini Flash) برای استخراج: (۱) متن/کد/خطای دقیق OCR و (۲) خلاصهٔ فنی نمودار، UI یا اینفوگرافیک. |
| **Audio & Voice** | `media_type` در `["voice_message", "audio_file"]` یا `mime_type` با شروع `audio/` | دانلود از `media_domain + file` (تا سقف `MAX_MEDIA_SIZE_MB=50`). آپلود از طریق **Gemini Files API** برای فایل‌های حجیم (و حذف بلافاصله پس از پردازش) جهت رونویسی دقیق فارسی/انگلیسی + نکات کلیدی فنی. |
| **Video & Animations** | `media_type` در `["video_file", "animation"]` یا `mime_type` با شروع `video/` | دانلود از `media_domain + file` (سقف `MAX_MEDIA_SIZE_MB=50`). استفاده از **Gemini Files API** (با حذف پس از پردازش) برای رونویسی صدا و توصیف دموی بصری/اسکرین‌کست. |
| **Documents & Code Files** | وجود `file` با `mime_type` (`application/pdf`, `text/*`, `application/json`, `.md`, `.py`, `.js` و ...) | - **PDF:** استخراج متن با PyMuPDF (`fitz`)؛ در صورت اسکن بودن (< 50 کاراکتر در صفحه)، fallback به Multimodal Vision API.<br>- **Text/Code/Markdown:** رمزگشایی مستقیم UTF-8.<br>- **آرشیوها (`.zip`, `.tar.gz`):** اعمال بررسی Path Traversal (`..`) و Zip Bomb (سقف بازشده 10MB و حداکثر ۲۰۰ فایل)؛ لیست ساختار دایرکتوری و استخراج `README*` / فایل‌های پیکربندی اصلی. |
| **Polls & Structured Data** | `poll`, `location_information`, `contact_information` | قالب‌بندی سؤال نظرسنجی، گزینه‌ها و توزیع آرا در قالب Markdown خوانا. |
| **Stickers** | `media_type == "sticker"` | استخراج `sticker_emoji` به عنوان متادیتای سبک و صرف‌نظر از پردازش سنگین Vision. |

---

## ۴. اسکیمای استاندارد (Canonical Schema) در دیتابیس رابطه‌ای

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

---

## ۵. اسکیمای حافظهٔ مکالمه (Conversational Memory Schema) در SQLite
برای پشتیبانی از سؤالات پیگیری چندمرحله‌ای در وب و بات تلگرام:
- **`ChatSession`:** فیلدهای `session_id` (کلید اصلی، UUID یا `tg_<chat_id>`)، `channel` (`web` | `telegram`)، `active_year_filter` (`int | None`)، `created_at` و `updated_at`.
- **`ChatMessage`:** فیلدهای `id` (کلید اصلی)، `session_id` (کلید خارجی)، `role` (`user` | `assistant`)، `content` (`text`)، `cited_post_ids` (`JSON list[int]`) و `created_at`.

</div>
