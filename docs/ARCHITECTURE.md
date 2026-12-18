<p align="center">
  <a href="ARCHITECTURE.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/ARCHITECTURE.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <strong>🏗️ Architecture</strong> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

# System Architecture & RAG Pipeline Design

## 1. High-Level System Architecture

The system follows a decoupled, service-oriented architecture centered around a single **FastAPI Core Backend** serving both the **Next.js Web UI** and the **Telegram Bot** over HTTP. Embeddings run **locally on CPU at zero API cost** via `fastembed` (`intfloat/multilingual-e5-large` + `Qdrant/bm25`), while LLM/multimodal layers support Gemini Flash and OpenAI-compatible free-tier providers (Groq, OpenRouter `:free`) alongside an optional offline Kaggle/Colab GPU backfill loop.

> [!WARNING]
> In multi-process and Docker deployments, **Qdrant MUST run in Server Mode** (`QDRANT_MODE=server`) and **SQLite MUST enable WAL Mode** (`PRAGMA journal_mode=WAL;`) on **local disk storage** (never NFS/network filesystems), with short batched ingestion writes. `QDRANT_MODE=local` uses a single-process file lock and will crash under concurrent access.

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

---

## 2. Persian Text Normalization & Local E5 Embeddings

> [!IMPORTANT]
>
> - **BM25 Normalization Parity:** Standard `Qdrant/bm25` (`fastembed`) does not normalize Persian orthography natively. `backend/app/utils/persian.py` MUST run identically at **index time** and **query time** before BM25 vectorization, while keeping display `clean_text` intact.
> - **E5 Prefix Discipline:** `intfloat/multilingual-e5-large` requires distinct prefixes. Always use `fastembed`'s `passage_embed(...)` at index time and `query_embed(...)` at query time.

1. Unify Arabic/Persian characters (`ك` -> `ک`, `ي` -> `ی`, `ة` -> `ه`).
2. **Canonical ZWNJ Handling:** Convert ZWNJ (`\u200c`) to a regular space for the BM25 sparse layer so `می‌خواهم` and `میخواهم` tokenize identically (keeping `clean_text` untouched for display).
3. Convert Persian/Arabic digits (`۰-۹`, `٠-٩`) to ASCII (`0-9`) so versions, years, and error codes match reliably.
4. Preserve English technical identifiers (`useEffect`, `--max-old-space-size`), CLI flags, and code blocks untouched.

---

## 3. Post-to-Chunk Hierarchy & Reply Thread Linking

1. **Contextual Header Prefix (Dense & LLM Prompt Only):**

   ```text
   [Post #8250 | Date: 2025-01-01 | Tags: #nodejs #vite | Sources: Telegram Post, Web Article]
   ```

   Include this header in **Dense embeddings** (`passage_embed`) and the **LLM generator prompt**, but **exclude it from BM25 input** (feed only normalized text, hashtags, and extracted text to BM25 to avoid IDF noise).
2. **Primary Post Chunk:** Contains `reply_context` + `clean_text` + `media_extractions` + `poll_text` + `correction_notes` (kept intact if under 1,200 tokens).
3. **Bidirectional Reply Thread Linking:**
   - **Child -> Parent:** Prepend `[Reply to Post #ID: <parent_snippet>]` when `reply_to_message_id` is set.
   - **Parent -> Child:** Update parent's `child_reply_ids`, append `correction_notes`, and mark the parent post `is_dirty=True` in SQLite so it re-chunks and re-indexes even when its `raw_hash` is unchanged.
4. **Secondary Deep-Context Chunks:** Long web articles and PDFs use Recursive Markdown Header/Paragraph Splitting (`chunk_size=1000`, `chunk_overlap=150`), inheriting parent metadata (`message_id`, `date_unixtime`, `telegram_url`, `reaction_score`, `source_url`).
5. **Deterministic IDs & Stale Cleanup:** Delete existing Qdrant points for `message_id` before upserting `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` points into `devtwitter_multilingual_e5_large`.

---

## 4. End-to-End Query-Time RAG Pipeline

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

> [!CAUTION]
> **Security, Grounding & Streaming Guardrails:**
>
> 1. **Abstention Before Popularity:** The Abstention Gate executes **before** applying `log1p` `reaction_score` boosting (`reaction_boost_weight * log1p(reaction_score) / 5.0`, default `REACTION_BOOST_WEIGHT=0.05`) so popular posts never bypass abstention.
> 2. **Streaming Citation State Machine:** Never emit unverified `[Post #ID]` tokens. Buffer **only** when `[` is followed by a prefix of `Post #` (so code like `arr[0]` is never delayed), validate against the whitelist (including prior session `cited_post_ids` on all non-`chitchat` follow-up turns, both `retrieve` and `history_only`), strip/fix invalid IDs, and persist the **sanitized** text to `ChatMessage`.
> 3. **Temporal Awareness & Prompt Injection:** Pass post dates into the generator prompt so the LLM notes older advice (e.g., *"این توصیه مربوط به سال ۲۰۲۱ است"*), wrap scraped snippets in untrusted-data delimiters, and avoid repetitive channel boilerplate in every reply.

---

## 5. Real-Time Streaming Sequence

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

---

## 6. API Contract (FastAPI)

| Method | Endpoint | Auth & Rate Limit | Request / Response Summary |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/chat` | `slowapi` (`CHAT_RATE_LIMIT`); `X-Bot-Secret` for `tg_*`; optional `X-Gemini-Api-Key` / `X-Gemini-Model` / `X-Admin-Key` | Body: `{ query, session_id, filters?: { year?, years?: int[], content_types? } }` -> `{ session_id, answer, sources[], quota, query_metadata }` (history & quota enforced server-side) |
| `POST` | `/api/v1/chat/stream` | Same as `/chat` | Same body as `/chat` -> Named SSE events: `event: token` (`{"text"}`), `event: sources` (`{"session_id", "sources", "quota", "query_metadata"}` with `ttft_ms`), `event: error` (`{"message"}`) |
| `GET` | `/api/v1/posts/{message_id}` | Public | Full enriched `EnrichedPost` details + `replies` for Post Inspector Drawer |
| `GET` | `/api/v1/popular-questions` | Public | Query `?limit=3` -> Returns live Top-N most-asked real user questions from SQLite `ChatMessageModel` |
| `GET` | `/api/v1/quota` | Optional `X-Admin-Key` / `X-Gemini-Api-Key`; `X-Bot-Secret` for `?session_id=tg_*` | Returns server-side daily free quota status (per-IP for Web, per `tg_<chat_id>` for Bot), reset countdown, or `owner` / `byok` bypass status |
| `GET` | `/api/v1/models` | Optional `X-Gemini-Api-Key` | Dynamically lists available `generateContent` Gemini models (1h cached) and validates user BYOK keys |
| `DELETE` | `/api/v1/sessions/{session_id}` | `X-Bot-Secret` required for `tg_*` | Deletes server-side `ChatSession` and its `ChatMessage` history |
| `POST` | `/api/v1/sync` | `X-Admin-Key` | Optional body `{ years?: int[], tiers?: str[], limit?: int }` -> `{ status: "started", years, tiers }` (incremental GitHub sync & indexing) |
| `GET` | `/api/v1/stats` | Public | Indexed post counts per year (used by dynamic UI/Bot filters), `content_types` breakdown, last sync |
| `GET` | `/health` | Public | Liveness/readiness check for Qdrant Server & SQLite |

---

## 7. Observability, Latency & Evaluation

- **TTFT Targets:** `p50 <= 1.5s`, `p95 <= 3.0s` (`retrieve` turns); `p50 <= 0.8s` (`history_only` / `chitchat` turns).
- **Structured Pipeline Tracing:** Emits stage latencies (`query_analysis_ms`, `retrieval_ms` including reranking, `ttft_ms` in streaming / `total_ms` in sync), split chat/ingestion spend (`MAX_DAILY_CHAT_COST_USD` / `MAX_DAILY_INGESTION_COST_USD`), top rerank score, abstention flag, and verified `cited_post_ids` (Langfuse env vars are config-ready / planned).
- **Offline Evaluation Harness:** `backend/eval/run_eval.py` evaluates a specified `--dataset` (with optional `--skip-judge`) on starter datasets (`golden_dev.json`: 5 cases, `golden_test.json`: 6 cases including ZWNJ and bilingual pairs; target expansion to `~25` / `~25–35`) and reports 95% Wilson confidence intervals for `Recall@5`, `Abstention Accuracy`, and `Faithfulness` (LLM-as-a-Judge), plus `MRR@5` point estimate and `TTFT_ms` (`p50`/`p95`).
