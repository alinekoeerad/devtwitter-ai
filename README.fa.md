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
| **کانتکست عمیق Multimodal** | استخراج دانش نه تنها از متن کپشن، بلکه از اسکرین‌شات‌ها (OCR)، PDFها، پیام‌های صوتی و ویدیویی، آرشیوهای کد، Pollها، `README.md` مخازن GitHub، رونویس YouTube و مقالات وب. |
| **Hybrid Search دوزبانه** | ترکیب بردارهای Dense (`gemini-embedding-001`) با بردارهای Sparse (`Qdrant/bm25`) روی متن نرمال‌سازی‌شدهٔ فارسی از طریق RRF، بسط کوئری FA/EN و Cross-Encoder Reranking. |
| **Thread دوطرفه و حافظهٔ مکالمه** | اتصال دوطرفهٔ `reply_to_message_id` و `child_reply_ids` / `correction_notes` و پشتیبانی از سؤالات پیگیری با Query Contextualization روی `chat_history`. |
| **تجربهٔ دوکاناله (Dual-Channel)** | هستهٔ یکپارچهٔ FastAPI برای وب‌اپلیکیشن Next.js 15 RTL (استریم SSE + کدهای `dir="auto"` + Source Cards) و Telegram Bot مبتنی بر `aiogram` v3. |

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

    GH["GitHub JSON & Media CDN"]:::src --> ING["Universal Extractors + Persian Normalizer"]:::proc
    ING --> CACHE["SQLite Cache (WAL) + Qdrant Hybrid"]:::store
    CACHE --> RAG["Query Analyzer + Hybrid RRF + Reranker + Gate"]:::proc
    RAG --> WEB["Next.js 15 RTL Web UI"]:::ui
    RAG --> BOT["Telegram Bot (aiogram v3)"]:::ui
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
| **برنامهٔ اجرایی (Implementation Plan)** | نقشهٔ راه ۵ فازی، چک‌لیست تسک‌ها و گیت‌های راستی‌آزمایی | [docs/fa/IMPLEMENTATION_PLAN.md](docs/fa/IMPLEMENTATION_PLAN.md) |

</div>
