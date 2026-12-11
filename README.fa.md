<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="README.fa.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<div align="center">
  <img src="docs/assets/devtwitter-logo.jpg" alt="DevTwitter Logo" width="130" />
  <h1>DevTwitter AI</h1>
  <p><strong>دستیار هوشمند دانش Multimodal و دوزبانه (فارسی/انگلیسی) بر پایهٔ RAG برای آرشیو @DevTwitter</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11+-0284c7?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/FastAPI-Async-0ea5e9?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Qdrant-Hybrid%20Search-1e293b?style=for-the-badge" alt="Qdrant" />
    <img src="https://img.shields.io/badge/Google-Gemini%202.5-0369a1?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Gemini" />
    <img src="https://img.shields.io/badge/Next.js-15%20RTL-0f172a?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" />
    <img src="https://img.shields.io/badge/aiogram-v3%20Bot-0284c7?style=for-the-badge&logo=telegram&logoColor=white" alt="aiogram" />
    <img src="https://img.shields.io/badge/Docker-Ready-1e293b?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
  </p>
</div>

<div dir="rtl">

> [!NOTE]
> این پروژه بر پایهٔ آرشیو عمومی کانال **«DevTwitter | توییت برنامه نویسی»** ([@DevTwitter](https://t.me/DevTwitter)) در مخزن [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data) ساخته شده است. معرفی کانال در بخش اختصاصی رابط کاربری و بات انجام می‌شود و در هر پیام چت تکرار نمی‌گردد.

---

## قابلیت‌های کلیدی

| قابلیت | توضیحات |
| :--- | :--- |
| **کانتکست عمیق Multimodal** | استخراج دانش از کپشن، اسکرین‌شات‌ها (OCR)، PDFها، پیام‌های صوتی/ویدیویی، آرشیوهای کد، Pollها، `README.md` مخازن GitHub، رونویس YouTube و مقالات وب (با محافظت هاپ ریدایرکت SSRF). |
| **Hybrid Search دوزبانه** | ترکیب Dense (`gemini-embedding-001`) و Sparse (`Qdrant/bm25`) روی متن نرمال‌سازی‌شدهٔ فارسی با RRF، مسیریابی نیت تک‌فراخوانی (`retrieve` \| `history_only` \| `chitchat`) و Cross-Encoder Reranking کالیبره‌شده. |
| **Reply Thread و نشست‌های سمت سرور** | اتصال دوطرفهٔ `reply_to_message_id` و `child_reply_ids` / `is_dirty`؛ نگهداری تاریخچه صرفاً سمت سرور (`UUIDv4` برای وب، `X-Bot-Secret` برای تلگرام) با محدودیت نرخ `slowapi`. |
| **استریم تاییدشده و رابط دوکاناله** | ماشین حالت استریم ارجاعات از نشت `[Post #ID]` جعلی جلوگیری می‌کند؛ شامل وب‌اپلیکیشن Next.js 15 RTL (فیلتر پویا و مسدودسازی `<img>`) و Telegram Bot (`aiogram` v3). |

---

## نمای کلی پایپ‌لاین

</div>

<div dir="ltr">

```mermaid
flowchart LR
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef proc fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef store fill:#1e293b,stroke:#0ea5e9,color:#f8fafc
    classDef ui fill:#0369a1,stroke:#7dd3fc,color:#ffffff

    GH["GitHub JSON & Media CDN"]:::src --> ING["Universal Extractors + SSRF Guard + Persian Normalizer"]:::proc
    ING --> CACHE["SQLite (WAL) + Qdrant Server (devtwitter_gemini_emb_001)"]:::store
    CACHE --> RAG["Intent Router + Hybrid RRF + Rerank Gate + Citation Stream Guard"]:::proc
    RAG --> WEB["Next.js 15 RTL Web UI (UUIDv4)"]:::ui
    RAG --> BOT["Telegram Bot (aiogram v3 + X-Bot-Secret)"]:::ui
```

</div>

<div dir="rtl">

---

## فهرست مستندات

| سند | تمرکز | لینک |
| :--- | :--- | :--- |
| **سند نیازمندی‌های محصول (PRD)** | موارد استفاده، قوانین برندینگ و ارجاع، محدودهٔ عملکردی، اهداف ارزیابی | [docs/fa/PRD.md](docs/fa/PRD.md) |
| **معماری سیستم (Architecture)** | نمودارهای Mermaid سیستم و پایپ‌لاین RAG، قرارداد API، مشاهده‌پذیری | [docs/fa/ARCHITECTURE.md](docs/fa/ARCHITECTURE.md) |
| **پشتهٔ فناوری (Tech Stack)** | کتابخانه‌های مصوب، ساختار پوشه‌ها، قوانین همزمانی، `.env.example` | [docs/fa/TECH_STACK.md](docs/fa/TECH_STACK.md) |
| **اسکیمای داده (Data Schema)** | اسکیمای JSON تلگرام، استخراج‌گرهای جامع، `EnrichedPost`، حافظهٔ گفتگو | [docs/fa/DATA_SCHEMA.md](docs/fa/DATA_SCHEMA.md) |
| **برنامهٔ اجرایی (Implementation Plan)** | نقشهٔ راه ۵ فازی، تست‌های واحد، Corpus Backfill و گیت‌های راستی‌آزمایی | [docs/fa/IMPLEMENTATION_PLAN.md](docs/fa/IMPLEMENTATION_PLAN.md) |
| **راهنمای مهندسی Agentها** | اصول تغییرناپذیر معماری، محدودیت‌های امنیتی و ترتیب اجرای فازها | [AGENTS.md](AGENTS.md) |

</div>
