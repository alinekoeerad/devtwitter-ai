<p align="center">
  <a href="../PRD.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="PRD.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../../README.fa.md">🏠 README</a> ·
  <strong>📋 PRD</strong> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

<div dir="rtl">

# سند نیازمندی‌های محصول (PRD): DevTwitter RAG Knowledge Assistant

## ۱. نمای کلی پروژه
پروژهٔ **DevTwitter RAG** یک سیستم هوشمند و Multimodal مبتنی بر Retrieval-Augmented Generation (RAG) است که بر پایهٔ آرشیو عمومی کانال تلگرامی مهندسی نرم‌افزار **«DevTwitter | توییت برنامه نویسی»** (`@DevTwitter`) ساخته می‌شود.

خروجی‌های سالانهٔ کانال به صورت JSON در مخزن [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data) و فایل‌های رسانه‌ای روی `https://media.dvtw.ir/` منتشر می‌شوند. هدف این پروژه تبدیل سال‌ها پست‌های بدون ساختار به یک پایگاه دانش قابل جستجو و محاوره‌ای در **وب‌اپلیکیشن مدرن RTL** و **Telegram Bot** است.

---

## ۲. برندینگ و ارجاع به کانال (Channel Attribution)
- **لوگوی رسمی کانال:** [`docs/assets/devtwitter-logo.jpg`](../assets/devtwitter-logo.jpg) (کپی‌شده در `frontend/public/images/devtwitter-logo.jpg`).

> [!IMPORTANT]
> **قانون طراحی ارجاع منبع:**
> - **بخش اختصاصی:** وب‌اپلیکیشن دارای یک **Channel Attribution Card** (در Sidebar/Footer) با لوگوی رسمی DevTwitter و لینک‌های `https://t.me/DevTwitter` و `https://github.com/DevTwitter/devtwitter-data` است. بات تلگرام نیز در `/start` و `/about` کانال را معرفی می‌کند.
> - **عدم تکرار کلیشه در هر پیام:** پاسخ‌های چت نباید در هر پیام به صورت تکراری منبع بودن کانال را توضیح دهند. پاسخ‌ها طبیعی و خلاصه هستند و فقط هنگام استناد به پست‌های خاص، Source Cards / ارجاع `[Post #ID]` نمایش داده می‌شود.

---

## ۳. مخاطبان هدف و موارد استفادهٔ اصلی (Core Use Cases)

| مورد استفاده | نیاز کاربر و رفتار مورد انتظار |
| :--- | :--- |
| **کشف ابزار و منابع** | پرسش *"چه ابزارهایی برای مانیتورینگ Postgres یا Docker معرفی شده؟"* -> پاسخ فارسی دسته‌بندی‌شده + لینک مستقیم به `t.me/DevTwitter/<id>` و مخازن. |
| **ترکیب کانتکست عمیق** | پاسخ به سؤالاتی که جواب آن‌ها داخل اسکرین‌شات (OCR)، PDF، ویس، ویدیو یا مقالهٔ وب / `README.md` لینک‌شده است. |
| **فیلتر زمانی و سالانه** | جستجوی روندها در بازهٔ مشخص (مثلاً *"خلاصهٔ تغییرات مهم JS/Node.js در سال ۲۰۲۵"*). |
| **ردیابی دوطرفهٔ Thread** | نمایش هم‌زمان کانتکست پست والد و ریپلای‌های اصلاحی بعدی (`reply_to_message_id` و `child_reply_ids`). |
| **دقت دوزبانه و فنی** | پشتیبانی روان از فارسی، فینگلیش و شناسه‌های دقیق انگلیسی (نام کتابخانه‌ها، فلگ‌های CLI و کدهای خطا). |
| **مکالمات چندمرحله‌ای** | پشتیبانی از سؤالات پیگیری (*"کدش رو به TypeScript بنویس"*) با زمینه‌سازی روی `chat_history`. |

---

## ۴. نیازمندی‌های عملکردی (Functional Requirements)

### ۴.۱ دریافت داده و استخراج جامع محتوا
- **همگام‌سازی خودکار با GitHub:** کشف پویا و دریافت فایل‌های JSON سالانه (`2020.json` تا `2026.json+`) از `DevTwitter/devtwitter-data` با تشخیص تغییر SHA و پیام‌های جدید/ویرایش‌شده.
- **پردازش جامع پیوست‌ها و لینک‌ها:** استخراج و نرمال‌سازی:
  - متن غنی و بلوک‌های کد (`text` / `text_entities`) با نرمال‌سازی قطعی فارسی (`utils/persian.py`).
  - زنجیرهٔ ریپلای دوطرفه (`reply_to_message_id`، `child_reply_ids`، `correction_notes`) و `forwarded_from`.
  - لینک‌های وب خارجی (مقالات با `trafilatura`، `README.md` مخازن GitHub و رونویس YouTube).
  - تصاویر (`photo`, `image/*`) با Multimodal Vision/OCR.
  - صوت/ویس (`voice_message`, `audio_file`) و ویدیو/انیمیشن (`video_file`, `animation`) با Gemini Files API.
  - اسناد و آرشیوها (PDF با PyMuPDF + fallback به Vision، کد/متن UTF-8، بازبینی امن `.zip`/`.tar.gz`).
  - المان‌های تعاملی (نتایج `poll` و `reactions`).

### ۴.۲ موتور RAG و کیفیت بازیابی
- **بازنویسی مکالمه‌محور کوئری:** بازنویسی سؤالات پیگیری با `chat_history` به کوئری مستقل پیش از جستجو.
- **Hybrid Search + Reranking:** ترکیب Dense (`gemini-embedding-001`) و Sparse (`Qdrant/bm25` روی متن نرمال‌سازی‌شدهٔ فارسی) با RRF، فیلتر متادیتا (`year`, `content_types`, `hashtags`)، Reranker چندزبانه و وزن سبک `reaction_score`.
- **گیت امتناع (Abstention Gate):** امتناع محترمانه به فارسی وقتی امتیاز برترین نتیجه کمتر از `RERANK_MIN_SCORE` باشد تا از توهم جلوگیری شود.
- **ارجاعات قابل راستی‌آزمایی:** تایید تمام `[Post #ID]`ها در برابر لیست کاندیداهای بازیابی‌شده پیش از ساخت Source Cards و دکمه‌های تلگرام.

### ۴.۳ رابط‌های کاربری دوکاناله
- **وب‌اپلیکیشن (رابط اصلی):** چیدمان RTL فارسی (`dir="rtl"`)، بلوک‌های کد `dir="auto"`، استریم SSE، فیلترهای سال/نوع محتوا، Source Cards و `ChannelAttributionCard.tsx`.
- **Telegram Bot:** مبتنی بر `aiogram` v3 متصل به FastAPI از طریق HTTP (`BACKEND_API_URL`)، حافظهٔ هر چت، دستورهای `/start`، `/about`، `/year <YYYY>`، `/stats`، `/sync` (ادمین) و دکمه‌های Inline.

---

## ۵. ارزیابی و استاندارد کیفیت (Evaluation & Quality Bar)

> [!TIP]
> پیش از تنظیم پارامترهای Retrieval یا پرامپت‌ها، یک **Golden Evaluation Dataset** (`backend/eval/golden_dataset.json` با ۳۰ تا ۵۰ سؤال) شامل متن، OCR، لینک وب، صوت/ویدیو، مکالمهٔ پیگیری و موارد خارج از آرشیو نگهداری و اجرا شود.

| متریک | هدف | محدوده |
| :--- | :--- | :--- |
| `Recall@5` | `>= 0.85` | بازیابی Hybrid RRF + Reranker روی سؤالات طلایی |
| `MRR@5` | `>= 0.70` | دقت رتبه‌بندی پست مرتبط اصلی |
| `Citation Accuracy` | `1.00` | صفر ارجاع ساختگی `[Post #ID]` (تاییدشده با Whitelist) |
| `Abstention Accuracy` | `>= 0.90` | امتناع صحیح در پرسش‌های خارج از آرشیو |

---

## ۶. نیازمندی‌های غیرعملکردی

> [!CAUTION]
> **کنترل‌های امنیت، هزینه و همزمانی:**
> - **Idempotency:** کش کردن تمام URLها و مدیاها در SQLite (`WAL Mode`) با هش SHA-256؛ پشتیبانی از `--dry-run` و سقف `MAX_DAILY_API_COST_USD`.
> - **تحمل خطا:** Exponential Backoff + Jitter در خطاهای `429`/`5xx`؛ ثبت `status="failed"` روی لینک‌های خراب/403 بدون توقف پایپ‌لاین.
> - **امنیت:** مسدودسازی SSRF، کنترل Zip Bomb / Path Traversal و ایزوله‌سازی Indirect Prompt Injection.

</div>
