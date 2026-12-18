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

این سیستم از یک معماری سرویس‌محور و جداشده (Decoupled) پیروی می‌کند که محور آن یک **FastAPI Core Backend** واحد است و هم **Next.js Web UI** و هم **Telegram Bot** را از طریق HTTP تغذیه می‌کند. Embeddingها **به صورت محلی روی CPU و بدون هزینهٔ API** با `fastembed` (`intfloat/multilingual-e5-large` + `Qdrant/bm25`) محاسبه می‌شوند و لایه‌های LLM/Multimodal از Gemini Flash و ارائه‌دهندگان رایگان سازگار با OpenAI (Groq، OpenRouter `:free`) در کنار حلقهٔ اختیاری Offline GPU Backfill در Kaggle/Colab پشتیبانی می‌کنند.

> [!WARNING]
> در استقرارهای Docker و چندپروسه‌ای، **Qdrant باید در حالت Server Mode** (`QDRANT_MODE=server`) و **SQLite در حالت WAL Mode** (`PRAGMA journal_mode=WAL;`) روی **دیسک محلی** (هرگز NFS/فایل‌سیستم شبکه‌ای) با تراکنش‌های کوتاه و دسته‌ای (Batched) اجرا شوند. حالت `QDRANT_MODE=local` قفل تک‌پروسه‌ای دارد و در دسترسی هم‌زمان دچار خطا می‌شود.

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
        GPU["Optional Offline GPU (Kaggle/Colab: faster-whisper + Qwen2.5-VL)"]:::src
    end

    subgraph Worker["Ingestion & Local Embedding Worker"]
        SYNC["GitHub Sync (SHA, ID Diff, --tiers & Smart Filter)"]:::worker
        EXT["Web/Doc Extractors + SSRF Hop Guard + Incremental Multimodal"]:::worker
        EMB["Local fastembed (E5-Large passage_embed + BM25) + Stale Cleanup"]:::worker
        SYNC --> EXT --> EMB
    end

    subgraph Storage["Persistent Hybrid Storage"]
        SQL["SQLite (WAL Local Disk: Posts, Caches, ChatSession/ChatMessage)"]:::db
        QD["Qdrant Server (devtwitter_multilingual_e5_large: Dense + BM25)"]:::db
    end

    subgraph Core["FastAPI Core RAG Engine"]
        RL["slowapi Rate Limit + Session Auth (UUIDv4 / X-Bot-Secret)"]:::core
        QA["Query Analyzer (Provider-Agnostic LLM: Intent + Rewrite + FA/EN)"]:::core
        RET["Local query_embed + Hybrid RRF + Reranker + Gate Before Boost"]:::core
        GEN["Grounded LLM + Streaming Citation State Machine"]:::core
        RL --> QA --> RET --> GEN
    end

    subgraph Clients["User Interfaces"]
        WEB["Next.js 15 RTL Web App (UUIDv4 session_id)"]:::client
        BOT["Telegram Bot (aiogram v3 + X-Bot-Secret)"]:::client
    end

    GH --> SYNC
    CDN --> EXT
    GPU <-->|"media_cache_io.py (JSONL)"| SQL
    EMB --> SQL
    EMB --> QD
    QD <--> RET
    SQL <--> RL
    GEN -->|"HTTP / SSE"| WEB
    GEN <-->|"HTTP / SSE"| BOT
```

</div>

<div dir="rtl">

---

## ۲. نرمال‌سازی متن فارسی و Embedding محلی E5

> [!IMPORTANT]
>
> - **برابری نرمال‌سازی BM25:** مدل پیش‌فرض `Qdrant/bm25` در `fastembed` قواعد نگارشی زبان فارسی را به صورت بومی یکسان‌سازی نمی‌کند. ماژول `backend/app/utils/persian.py` باید دقیقاً به شکل یکسان هم در **زمان Index** و هم در **زمان Query** پیش از بردارسازی BM25 اجرا شود و در عین حال `clean_text` نمایشی دست‌نخورده بماند.
> - **انضباط پیشوند E5:** مدل `intfloat/multilingual-e5-large` به پیشوندهای مجزا نیاز دارد. همیشه در زمان Index از `passage_embed(...)` و در زمان Query از `query_embed(...)` در `fastembed` استفاده کنید.

1. یکسان‌سازی حروف عربی و فارسی (`ك` -> `ک`، `ي` -> `ی`، `ة` -> `ه`).
2. **مدیریت استاندارد ZWNJ:** تبدیل نیم‌فاصله (`\u200c`) به فاصلهٔ معمولی در لایهٔ BM25 تا `می‌خواهم` و `میخواهم` توکن یکسانی تولید کنند (ضمن حفظ ZWNJ در `clean_text` نمایشی).
3. تبدیل اعداد فارسی و عربی (`۰-۹`، `٠-٩`) به ارقام انگلیسی (`0-9`) برای تطبیق دقیق نسخه‌ها، سال‌ها و کدهای خطا.
4. دست‌نخورده نگه داشتن شناسه‌های فنی انگلیسی (`useEffect`, `--max-old-space-size`)، فلگ‌های CLI و بلوک‌های کد.

---

## ۳. سلسله‌مراتب Post-to-Chunk Hierarchy و اتصال Reply Thread

1. **Contextual Header Prefix (فقط در Dense و پرامپت LLM):**
   `[Post #8250 | Date: 2025-01-01 | Tags: #nodejs #vite | Sources: Telegram Post, Web Article]`
   این هدر در **Dense Embeddings** (`passage_embed`) و **پرامپت Generator** قرار می‌گیرد، اما **از ورودی BM25 حذف می‌شود** (فقط متن نرمال‌سازی‌شده، هشتگ‌ها و متن استخراج‌شده به BM25 داده می‌شود تا نویز IDF ایجاد نشود).
2. **چانک اصلی پست (Primary Post Chunk):** شامل `reply_context` + `clean_text` + `media_extractions` + `poll_text` + `correction_notes` (در صورت زیر ۱۲۰۰ توکن بودن یکپارچه حفظ می‌شود).
3. **اتصال دوطرفهٔ Reply Thread:**
   - **فرزند به والد:** افزودن `[Reply to Post #ID: <parent_snippet>]` وقتی `reply_to_message_id` مقدار دارد.
   - **والد به فرزند:** به‌روزرسانی `child_reply_ids`، افزودن `correction_notes` و علامت‌گذاری `is_dirty=True` روی پست والد در SQLite تا حتی با ثابت ماندن `raw_hash` دوباره چانک و ایندکس شود.
4. **چانک‌های ثانویهٔ کانتکست عمیق:** مقالات وب و PDFهای طولانی با Recursive Markdown Header/Paragraph Splitting (`chunk_size=1000`، `chunk_overlap=150`) تقسیم شده و متادیتای والد (`message_id`, `date_unixtime`, `telegram_url`, `reaction_score`, `source_url`) را به ارث می‌برند.
5. **شناسه‌های قطعی و پاکسازی چانک‌های قدیمی:** پیش از upsert نقاط `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` در `devtwitter_multilingual_e5_large`، تمام نقاط قبلی آن `message_id` از Qdrant حذف می‌شوند.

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

    REQ["query + session_id (Server SQLite History)"]:::input --> QA["Query Analyzer (1 Call: Intent + Rewrite + Filters + FA/EN)"]:::stage
    QA --> INT{"intent?"}:::decision
    INT -->|"chitchat / history_only"| HIST["Bypass Qdrant (history_only: prior cited_post_ids; chitchat: empty whitelist)"]:::stage
    INT -->|"retrieve (default)"| PN["Local query_embed (E5-Large) + Persian Normalizer (BM25)"]:::stage
    PN --> HYB["Qdrant Hybrid RRF (Dense FA/EN + Sparse BM25, Top 25)"]:::stage
    HYB --> RR["Pinned Reranker (Jina / Cohere / LLM can_answer)"]:::stage
    RR --> GATE{"Passes JINA/COHERE_MIN_SCORE or can_answer?"}:::decision
    GATE -->|"No"| AB["Polite Persian Abstention"]:::abstain
    GATE -->|"Yes"| BOOST["Apply log1p reaction_score Boost + Max 2/Post Dedup"]:::stage
    BOOST --> LLM["Provider-Agnostic Grounded LLM (Dates + Untrusted Delimiters, SSE)"]:::stage
    HIST --> LLM
    LLM --> SM["Streaming Citation State Machine (Buffer only on [Post # prefix)"]:::safe
    SM --> OUT["Verified SSE Stream + Source Cards + Save Sanitized ChatMessage"]:::input
```

</div>

<div dir="rtl">

> [!CAUTION]
> **کنترل‌های امنیتی، استناد و استریم:**
>
> ۱. **گیت امتناع پیش از محبوبیت:** گیت امتناع **پیش از** اعمال بوست `log1p` روی `reaction_score` (با فرمول `reaction_boost_weight * log1p(reaction_score) / 5.0` و پیش‌فرض `REACTION_BOOST_WEIGHT=0.05`) اجرا می‌شود تا پست‌های محبوب نتوانند امتناع را دور بزنند.
> ۲. **ماشین حالت استریم ارجاعات:** هرگز `[Post #ID]` تاییدنشده به کلاینت ارسال نمی‌شود. بافر **فقط** وقتی `[` با پیشوند `Post #` همراه باشد فعال می‌شود (بنابراین `arr[0]` تاخیر نمی‌خورد)، شناسه‌ها با Whitelist (شامل `cited_post_ids` نوبت‌های قبل در تمام نوبت‌های غیرِ `chitchat` اعم از `retrieve` و `history_only`) بررسی و متن **پاکسازی‌شده** در `ChatMessage` ذخیره می‌شود.
> ۳. **آگاهی زمانی و Prompt Injection:** تاریخ پست‌ها به پرامپت Generator ارسال می‌شود تا توصیه‌های قدیمی‌تر با تاریخشان ذکر شوند (*"این توصیه مربوط به سال ۲۰۲۱ است"*)؛ متون وب در تگ‌های untrusted-data ایزوله می‌شوند و کلیشهٔ معرفی کانال در هر پیام تکرار نمی‌شود.

---

## ۵. نمودار توالی استریم بلادرنگ (Real-Time Streaming Sequence)

</div>

<div dir="ltr">

```mermaid
sequenceDiagram
    autonumber
    actor User as Client (Web UI / Telegram Bot)
    participant API as FastAPI Core (slowapi + Session Auth)
    participant SQL as SQLite (WAL)
    participant QD as Qdrant (devtwitter_multilingual_e5_large)
    participant RR as Reranker API
    participant LLM as LLM Provider (Gemini / OpenAI-Compat)

    User->>API: POST /api/v1/chat/stream (query, session_id, filters)
    API->>SQL: Load MAX_HISTORY_TURNS=8 from SQLite (prompts use recent history[-6:])
    SQL-->>API: Prior turns + prior cited_post_ids
    API->>LLM: Single call -> intent, standalone rewrite, filters, FA/EN variants
    LLM-->>API: intent (retrieve | history_only | chitchat)
    alt intent == retrieve
        API->>QD: Hybrid RRF search (Local query_embed E5 + Normalized BM25)
        QD-->>API: Top 25 candidate chunks
        API->>RR: Pinned Reranker (Jina v2 / Cohere v3.5 / LLM can_answer)
        RR-->>API: Top candidates + scores
        Note over API: Abstention Gate runs BEFORE log1p reaction_score boost
    end
    alt Abstention triggered
        API-->>User: SSE polite Persian abstention
    else Grounded response
        API->>LLM: Stream answer (post dates + untrusted-data delimiters)
        loop Token Streaming
            LLM-->>API: Token chunk
            Note over API: Buffer ONLY on '[' + prefix of 'Post #' -> verify whitelist
            API-->>User: Verified SSE chunk
        end
        API->>SQL: Persist sanitized assistant text + cited_post_ids
        API-->>User: SSE final verified sources event
    end
```

</div>

<div dir="rtl">

---

## ۶. قرارداد API در FastAPI

| Method | Endpoint | Auth & Rate Limit | خلاصهٔ درخواست و پاسخ |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/chat` | `slowapi` (`CHAT_RATE_LIMIT`)؛ `X-Bot-Secret` برای `tg_*`؛ هدرهای اختیاری `X-Gemini-Api-Key` / `X-Gemini-Model` / `X-Admin-Key` | بدنه: `{ query, session_id, filters?: { year?, years?: int[], content_types? } }` -> `{ session_id, answer, sources[], quota, query_metadata }` (تاریخچه و سهمیه از سرور) |
| `POST` | `/api/v1/chat/stream` | همانند `/chat` | همان بدنهٔ `/chat` -> رویدادهای نام‌گذاری‌شدهٔ SSE: `event: token` (`{"text"}`)، `event: sources` (`{"session_id", "sources", "quota", "query_metadata"}` با `ttft_ms`)، `event: error` (`{"message"}`) |
| `GET` | `/api/v1/posts/{message_id}` | Public | دریافت جزئیات کامل `EnrichedPost` به همراه `replies` برای پنل بازرسی پست |
| `GET` | `/api/v1/popular-questions` | Public | پارامتر `?limit=3` -> دریافت ۳ پرسش پرتکرار واقعی کاربران از `ChatMessageModel` در SQLite |
| `GET` | `/api/v1/quota` | اختیاری `X-Admin-Key` / `X-Gemini-Api-Key`؛ و `X-Bot-Secret` برای `?session_id=tg_*` | وضعیت سهمیهٔ رایگان روزانه سمت سرور (به ازای IP در وب و به ازای `tg_<chat_id>` در تلگرام)، زمان بازنشانی یا وضعیت معافیت `owner` / `byok` |
| `GET` | `/api/v1/models` | اختیاری `X-Gemini-Api-Key` | دریافت پویای مدل‌های `generateContent` جمینای (کش ۱ ساعته) و اعتبارسنجی کلید شخصی |
| `DELETE` | `/api/v1/sessions/{session_id}` | برای `tg_*` نیازمند `X-Bot-Secret` | حذف نشست `ChatSession` و تاریخچهٔ `ChatMessage` سمت سرور |
| `POST` | `/api/v1/sync` | `X-Admin-Key` | بدنهٔ اختیاری `{ years?: int[], tiers?: str[], limit?: int }` -> `{ status: "started", years, tiers }` (همگام‌سازی تدریجی GitHub) |
| `GET` | `/api/v1/stats` | Public | آمار پست‌های ایندکس‌شده به تفکیک سال (برای فیلترهای پویای UI/Bot)، `content_types` و آخرین Sync |
| `GET` | `/health` | Public | بررسی سلامت اتصال به Qdrant Server و SQLite |

---

## ۷. مشاهده‌پذیری، تاخیر و ارزیابی (Observability, Latency & Evaluation)

- **اهداف TTFT:** در حالت `retrieve` برابر `p50 <= 1.5s` و `p95 <= 3.0s`؛ در حالت `history_only` / `chitchat` برابر `p50 <= 0.8s`.
- **ردیابی ساختاریافتهٔ پایپ‌لاین:** ثبت زمان‌بندی مراحل (`query_analysis_ms`، `retrieval_ms` شامل Rerank، `ttft_ms` در استریم / `total_ms` در پاسخ هم‌زمان)، تفکیک هزینهٔ چت و Ingestion (`MAX_DAILY_CHAT_COST_USD` / `MAX_DAILY_INGESTION_COST_USD`)، امتیاز برتر Reranker، وضعیت Abstention و `cited_post_ids` تاییدشده (متغیرهای Langfuse در تنظیمات آماده/برنامه‌ریزی شده‌اند).
- **هارنس ارزیابی آفلاین:** اسکریپت `backend/eval/run_eval.py` یک `--dataset` مشخص (با گزینهٔ `--skip-judge`) را روی دیتاست‌های پایه (`golden_dev.json`: ۵ سؤال، `golden_test.json`: ۶ سؤال شامل حالت‌های ZWNJ و جفت‌های دوزبانه؛ هدف توسعه به `~۲۵` / `~۲۵–۳۵`) ارزیابی کرده و **بازهٔ اطمینان ۹۵٪ ویلسون** را برای `Recall@5`، `Abstention Accuracy` و `Faithfulness` (با LLM-as-a-Judge) به همراه برآورد نقطه‌ای `MRR@5` و `TTFT_ms` (`p50`/`p95`) گزارش می‌دهد.

</div>
