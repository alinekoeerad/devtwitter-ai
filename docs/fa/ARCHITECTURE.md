<p align="center">
  <a href="../ARCHITECTURE.md"><img src="https://img.shields.io/badge/English-Switch-1e293b?style=for-the-badge" alt="English" /></a>
  <a href="ARCHITECTURE.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-%D9%81%D8%B9%D8%A7%D9%84-0284c7?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../../README.fa.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <strong>🏗️ Architecture</strong> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

<div dir="rtl">

# معماری سیستم و طراحی پایپ‌لاین RAG

## ۱. معماری کلان سیستم (High-Level System Architecture)
این سیستم از یک معماری سرویس‌محور و جداشده (Decoupled) پیروی می‌کند که محور آن یک **FastAPI Core Backend** واحد است و هم **Next.js Web UI** و هم **Telegram Bot** را از طریق HTTP تغذیه می‌کند.

> [!WARNING]
> در استقرارهای Docker و چندپروسه‌ای، **Qdrant باید در حالت Server Mode** (`QDRANT_MODE=server`) و **SQLite در حالت WAL Mode** (`PRAGMA journal_mode=WAL;`) اجرا شوند. حالت `QDRANT_MODE=local` از قفل فایل تک‌پروسه‌ای استفاده می‌کند و در دسترسی هم‌زمان دچار خطا می‌شود.

</div>

<div dir="ltr">

```mermaid
flowchart TB
    classDef src fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef worker fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef db fill:#1e293b,stroke:#0ea5e9,color:#f8fafc
    classDef core fill:#075985,stroke:#38bdf8,color:#ffffff
    classDef client fill:#0369a1,stroke:#7dd3fc,color:#ffffff

    subgraph Sources["External Data Sources"]
        GH["GitHub Repo (DevTwitter/devtwitter-data)"]:::src
        CDN["Media CDN (https://media.dvtw.ir/)"]:::src
    end

    subgraph Worker["Ingestion & Multimodal Worker"]
        SYNC["GitHub Sync (SHA & ID Diffing)"]:::worker
        EXT["Universal Extractors (Text, Web, Vision, Audio, Video, PDF)"]:::worker
        NORM1["Persian Normalizer + SSRF / Archive Guards"]:::worker
        SYNC --> EXT --> NORM1
    end

    subgraph Storage["Persistent Hybrid Storage"]
        SQL["SQLite (WAL Mode: Posts, UrlCache, MediaCache, ChatHistory)"]:::db
        QD["Qdrant Server Mode (Dense + Normalized Sparse BM25)"]:::db
    end

    subgraph Core["FastAPI Core RAG Engine"]
        QA["Query Analyzer (Contextualize + Filters + FA/EN)"]:::core
        RET["Hybrid RRF + Cross-Encoder Rerank + Reaction Boost"]:::core
        GATE["Abstention Gate + Grounded LLM (SSE) + Citation Verifier"]:::core
        QA --> RET --> GATE
    end

    subgraph Clients["User Interfaces"]
        WEB["Next.js 15 RTL Web App"]:::client
        BOT["Telegram Bot (aiogram v3)"]:::client
    end

    GH --> SYNC
    CDN --> EXT
    NORM1 --> SQL
    NORM1 --> QD
    QD <--> RET
    SQL <--> QA
    GATE -->|"HTTP / SSE"| WEB
    GATE <-->|"HTTP API"| BOT
```

</div>

<div dir="rtl">

---

## ۲. لایهٔ نرمال‌سازی متن فارسی (Persian Text Normalization)

> [!IMPORTANT]
> مدل پیش‌فرض `Qdrant/bm25` در `fastembed` قواعد نگارشی زبان فارسی را به صورت بومی یکسان‌سازی نمی‌کند. ماژول `backend/app/utils/persian.py` باید دقیقاً به شکل یکسان هم در **زمان Index** و هم در **زمان Query** پیش از بردارسازی BM25 اجرا شود.

1. یکسان‌سازی حروف عربی و فارسی (`ك` -> `ک`، `ي` -> `ی`، `ة` -> `ه`).
2. نرمال‌سازی نیم‌فاصله (ZWNJ) و حذف کاراکترهای کنترلی اضافی.
3. تبدیل اعداد فارسی و عربی (`۰-۹`، `٠-٩`) به ارقام انگلیسی (`0-9`) برای تطبیق دقیق نسخه‌ها، سال‌ها و کدهای خطا.
4. دست‌نخورده نگه داشتن شناسه‌های فنی انگلیسی، فلگ‌های CLI و بلوک‌های کد.

---

## ۳. استراتژی Parent-Child Semantic Chunking و Indexing
1. **Contextual Header Prefix (تزریق در ابتدای هر چانک):**
   `[Post #8250 | Date: 2025-01-01 | Tags: #nodejs #vite | Sources: Telegram Post, Web Article]`
2. **چانک اصلی پست (Primary Post Chunk):** شامل `reply_context` + `clean_text` + `media_extractions` + `poll_text` + `correction_notes` (در صورت زیر ۱۲۰۰ توکن بودن یکپارچه حفظ می‌شود).
3. **اتصال دوطرفهٔ ریپلای و اصلاحیه (Bidirectional Reply Linking):**
   - **فرزند به والد:** افزودن `[Reply to Post #ID: <parent_snippet>]` وقتی `reply_to_message_id` مقدار دارد.
   - **والد به فرزند:** به‌روزرسانی `child_reply_ids` و افزودن `correction_notes` روی پست والد تا جستجو روی پست اصلی نیز اصلاحیه‌های بعدی را نشان دهد.
4. **چانک‌های ثانویهٔ کانتکست عمیق:** مقالات وب و PDFهای طولانی با Recursive Markdown Header/Paragraph Splitting (`chunk_size=1000`، `chunk_overlap=150`) تقسیم شده و متادیتای والد (`message_id`, `date_unixtime`, `telegram_url`, `reaction_score`, `source_url`) را به ارث می‌برند.

---

## ۴. پایپ‌لاین سرتاسری زمان کوئری (Query-Time RAG Pipeline)

</div>

<div dir="ltr">

```mermaid
flowchart LR
    classDef input fill:#0f172a,stroke:#38bdf8,color:#f8fafc
    classDef stage fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef decision fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef safe fill:#065f46,stroke:#34d399,color:#ecfdf5
    classDef abstain fill:#7f1d1d,stroke:#f87171,color:#fef2f2

    U["User Query + chat_history"]:::input --> QA["Query Analyzer (Standalone Rewrite + Filters + FA/EN)"]:::stage
    QA --> PN["Persian Normalizer"]:::stage
    PN --> HYB["Qdrant Hybrid RRF (Dense FA/EN + Sparse BM25, Top 25)"]:::stage
    HYB --> RR["Multilingual Reranker + Reaction Boost + Max 2/Post Dedup"]:::stage
    RR --> GATE{"Top Score >= RERANK_MIN_SCORE (0.25)?"}:::decision
    GATE -->|"No"| AB["Polite Persian Abstention"]:::abstain
    GATE -->|"Yes"| LLM["Grounded Gemini LLM (Untrusted Data Delimiters, SSE)"]:::stage
    LLM --> VER["Citation Whitelist Verifier ([Post #ID] check)"]:::safe
    VER --> OUT["Streamed Answer + Verified Source Cards"]:::input
```

</div>

<div dir="rtl">

> [!CAUTION]
> **کنترل‌های امنیتی و جلوگیری از توهم:**
> ۱. **ایزوله‌سازی Indirect Prompt Injection:** متن استخراج‌شده از صفحات وب و READMEها در تگ‌های جداگانه قرار می‌گیرند تا صرفاً به عنوان داده تفسیر شوند نه دستور.
> ۲. **Citation Verification پس از تولید:** تمام `[Post #ID]`های خروجی مدل با لیست سفید شناسه‌های بازیابی‌شده تطبیق داده می‌شوند.
> ۳. **پرهیز از تکرار کلیشه‌ای:** پاسخ‌ها طبیعی و خلاصه هستند و در هر پیام نام کانال به عنوان منبع تکرار نمی‌شود.

---

## ۵. نمودار توالی استریم بلادرنگ (Real-Time Streaming Sequence)

</div>

<div dir="ltr">

```mermaid
sequenceDiagram
    autonumber
    actor User as Client (Web UI / Telegram Bot)
    participant API as FastAPI Core
    participant QD as Qdrant (Server Mode)
    participant RR as Reranker API
    participant LLM as Gemini LLM

    User->>API: POST /api/v1/chat/stream (query, chat_history, filters)
    API->>LLM: Contextualize & expand query (FA + EN + filters)
    LLM-->>API: Standalone query + variants + filters
    API->>QD: Hybrid RRF search (Dense + Normalized BM25)
    QD-->>API: Top 25 candidate chunks
    API->>RR: Rerank candidates + apply reaction_score boost
    RR-->>API: Top 6-8 deduplicated chunks
    alt Top score < RERANK_MIN_SCORE
        API-->>User: SSE polite abstention message
    else Top score >= RERANK_MIN_SCORE
        API->>LLM: Stream grounded answer with untrusted-data delimiters
        loop Token Streaming
            LLM-->>API: Token chunk
            API-->>User: SSE data chunk
        end
        API->>API: Verify [Post #ID] citations against whitelist
        API-->>User: SSE final sources event
    end
```

</div>

<div dir="rtl">

---

## ۶. قرارداد API در FastAPI

| Method | Endpoint | Auth | خلاصهٔ درخواست و پاسخ |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/chat` | Public | بدنه: `{ query, session_id?, chat_history?, filters? }` -> `{ answer, sources[], query_metadata }` |
| `POST` | `/api/v1/chat/stream` | Public | همان بدنهٔ `/chat` -> استریم توکن‌های SSE + رویداد نهایی `sources` تاییدشده |
| `GET` | `/api/v1/posts/{message_id}` | Public | دریافت جزئیات کامل `EnrichedPost` برای پیش‌نمایش در UI |
| `POST` | `/api/v1/sync` | `X-Admin-Key` | اجرای همگام‌سازی تدریجی با مخزن GitHub |
| `GET` | `/api/v1/stats` | Public | آمار پست‌های ایندکس‌شده به تفکیک سال، نوع مدیا و آخرین Sync |
| `GET` | `/health` | Public | بررسی سلامت اتصال به Qdrant Server و SQLite |

---

## ۷. مشاهده‌پذیری و ارزیابی (Observability & Evaluation)
- **ردیابی ساختاریافتهٔ پایپ‌لاین:** ثبت `query_analysis_ms`، `retrieval_ms`، `rerank_ms`، `generation_ms`، مصرف توکن، امتیاز برتر Reranker، وضعیت Abstention و `message_id`های استنادشده (با قابلیت اتصال اختیاری به Langfuse).
- **هارنس ارزیابی آفلاین:** اسکریپت `backend/eval/run_eval.py` متریک‌های `Recall@5`، `MRR@5`، `Citation Accuracy` و `Abstention Accuracy` را روی `backend/eval/golden_dataset.json` می‌سنجد.

</div>
