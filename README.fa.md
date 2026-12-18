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
    <img src="https://img.shields.io/badge/fastembed-E5--Large-0369a1?style=for-the-badge" alt="fastembed" />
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
| **Embedding محلی بدون هزینه** | محاسبهٔ بردارهای Dense روی CPU با `fastembed` (`intfloat/multilingual-e5-large` با `passage_embed` / `query_embed`) در کنار Sparse `Qdrant/bm25` — بدون هزینهٔ API یا محدودیت TPM. |
| **فیلتر هوشمند مدیا و Offline GPU** | رد کردن GIFها و استیکرها، اولویت OCR برای کپشن‌های کوتاه، استخراج صوت + فریم‌های ویدیو با `ffmpeg` و اتصال به GPUهای رایگان Kaggle/Colab (`faster-whisper` + `Qwen2.5-VL-7B`) از طریق `media_cache_io.py`. |
| **Hybrid Search و Intent Routing** | LLM مستقل از ارائه‌دهنده (`gemini-2.5-flash` + `gemini-3.5-flash-lite` با fallback خودکار `404`، یا Groq/OpenRouter `:free`) برای مسیریابی تک‌فراخوانی `retrieve` \| `history_only` \| `chitchat`، انکود هم‌زمان Dense+BM25، ادغام RRF و Reranking کالیبره‌شده. |
| **Reply Thread، سهمیه و نشست‌های سرور** | اتصال دوطرفهٔ `reply_to_message_id` و `child_reply_ids` / `is_dirty`؛ نگهداری تاریخچه صرفاً سمت سرور (`UUIDv4` برای وب، `X-Bot-Secret` برای تلگرام) با محدودیت نرخ `slowapi`، سهمیهٔ روزانهٔ IP (`DailyQuotaModel`) و کلید موقت BYOK (`X-Gemini-Api-Key`). |
| **استریم تاییدشده و رابط دوکاناله** | ماشین حالت استریم ارجاعات از نشت `[Post #ID]` جعلی جلوگیری می‌کند؛ شامل وب‌اپلیکیشن Next.js 15 RTL (پورت `3010:3000`، لوگوی هماهنگ با تم تیره/روشن، فیلتر چندسالهٔ پویا `FilterBar`، پرتکرارترین پرسش‌ها و مسدودسازی `<img>`) و Telegram Bot (`aiogram` v3 با استریم SSE، جدول‌های `<blockquote>`، `/start` پویا، `/year` چندساله، `/api` کلید موقت BYOK و سهمیه، `/model` انتخابگر زندهٔ مدل و `/new`). |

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

    GH["GitHub JSON, Media CDN & Offline GPU"]:::src --> ING["Smart Extractors + SSRF Guard + Local E5/BM25"]:::proc
    ING --> CACHE["SQLite (WAL) + Qdrant Server (devtwitter_multilingual_e5_large)"]:::store
    CACHE --> RAG["Intent Router + Hybrid RRF + Rerank Gate + Citation Stream Guard"]:::proc
    RAG --> WEB["Next.js 15 RTL Web UI (Port 3010, UUIDv4, BYOK)"]:::ui
    RAG --> BOT["Telegram Bot (aiogram v3 + SSE + X-Bot-Secret)"]:::ui
```

</div>

<div dir="rtl">

---

## راه‌اندازی سریع و Backfill کامل آرشیو

- **Docker Compose (۴ سرویس):** با اجرای `docker compose up -d --build` وب‌اپ روی `http://localhost:3010`، API روی `http://localhost:8000`، سرور Qdrant روی `127.0.0.1:6333` و Telegram Bot به‌صورت خودکار بالا می‌آیند. برای اجرای Frontend خارج از Docker (`npm run dev` روی پورت `3010`)، فایل `frontend/.env.local.example` (`NEXT_PUBLIC_API_URL=http://localhost:8000`) را کپی کنید.
- **Backfill رایگان ۶ ساله (`2020–2025`):** نوت‌بوک `notebooks/colab_full_backfill.ipynb` را روی GPU رایگان Colab T4 (با ذخیرهٔ خودکار checkpoint سال‌به‌سال روی Google Drive) اجرا کنید و با دستور `python -m scripts.restore_from_colab --bundle path/to/devtwitter_backfill_bundle.zip` دیتابیس کامل (`۱۰٬۰۵۰` پست، `۴٬۲۹۸` کش وب و `۱۴٬۰۴۰` نقطه در Qdrant) را بازیابی نمایید. برای Backfill اختیاری و رایگان مدیا روی GPU از `notebooks/colab_offline_media_gpu.ipynb` در کنار `scripts/media_cache_io.py` استفاده کنید.
- **تست‌ها و CI:** شامل **۳۸ تست واحد `pytest`** و بیلد Next.js از طریق `.github/workflows/ci.yml`.

---

## فهرست مستندات

| سند | تمرکز | لینک |
| :--- | :--- | :--- |
| **سند نیازمندی‌های محصول (PRD)** | موارد استفاده، قوانین برندینگ و ارجاع، محدودهٔ عملکردی، اهداف ارزیابی | [docs/fa/PRD.md](docs/fa/PRD.md) |
| **معماری سیستم (Architecture)** | نمودارهای Mermaid سیستم و پایپ‌لاین RAG، قرارداد API، مشاهده‌پذیری | [docs/fa/ARCHITECTURE.md](docs/fa/ARCHITECTURE.md) |
| **پشتهٔ فناوری (Tech Stack)** | کتابخانه‌های مصوب، ساختار پوشه‌ها، قوانین همزمانی، `.env.example` | [docs/fa/TECH_STACK.md](docs/fa/TECH_STACK.md) |
| **اسکیمای داده (Data Schema)** | اسکیمای JSON تلگرام، Offline GPU Backfill، `EnrichedPost`، حافظهٔ گفتگو | [docs/fa/DATA_SCHEMA.md](docs/fa/DATA_SCHEMA.md) |
| **برنامهٔ اجرایی (Implementation Plan)** | نقشهٔ راه ۵ فازی، تست‌های واحد، Corpus Backfill و گیت‌های راستی‌آزمایی | [docs/fa/IMPLEMENTATION_PLAN.md](docs/fa/IMPLEMENTATION_PLAN.md) |
| **راهنمای مهندسی Agentها** | اصول تغییرناپذیر معماری، محدودیت‌های امنیتی و ترتیب اجرای فازها | [AGENTS.md](AGENTS.md) |

</div>
