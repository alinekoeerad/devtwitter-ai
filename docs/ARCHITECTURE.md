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
The system follows a decoupled, service-oriented architecture centered around a single **FastAPI Core Backend** serving both the **Next.js Web UI** and the **Telegram Bot** over HTTP.

> [!WARNING]
> In multi-process and Docker deployments, **Qdrant MUST run in Server Mode** (`QDRANT_MODE=server`) and **SQLite MUST enable WAL Mode** (`PRAGMA journal_mode=WAL;`). `QDRANT_MODE=local` uses a single-process file lock and will crash under concurrent access.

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

---

## 2. Persian Text Normalization Layer

> [!IMPORTANT]
> Standard `Qdrant/bm25` (`fastembed`) does not normalize Persian orthography natively. `backend/app/utils/persian.py` MUST run identically at **index time** and **query time** before BM25 vectorization.

1. Unify Arabic/Persian characters (`ك` -> `ک`, `ي` -> `ی`, `ة` -> `ه`).
2. Normalize ZWNJ (نیم‌فاصله) spacing and strip zero-width/control clutter.
3. Convert Persian/Arabic digits (`۰-۹`, `٠-٩`) to ASCII (`0-9`) so versions, years, and error codes match reliably.
4. Preserve English technical identifiers, CLI flags, and code blocks untouched.

---

## 3. Parent-Child Semantic Chunking & Indexing
1. **Contextual Header Prefix (Injected into every chunk):**
   ```text
   [Post #8250 | Date: 2025-01-01 | Tags: #nodejs #vite | Sources: Telegram Post, Web Article]
   ```
2. **Primary Post Chunk:** Contains `reply_context` + `clean_text` + `media_extractions` + `poll_text` + `correction_notes` (kept intact if under 1,200 tokens).
3. **Bidirectional Reply & Correction Linking:**
   - **Child -> Parent:** Prepend `[Reply to Post #ID: <parent_snippet>]` when `reply_to_message_id` is set.
   - **Parent -> Child:** Update parent's `child_reply_ids` and attach `correction_notes` so queries hitting the original post also surface later corrections.
4. **Secondary Deep-Context Chunks:** Long web articles and PDFs use Recursive Markdown Header/Paragraph Splitting (`chunk_size=1000`, `chunk_overlap=150`), inheriting parent metadata (`message_id`, `date_unixtime`, `telegram_url`, `reaction_score`, `source_url`).

---

## 4. End-to-End Query-Time RAG Pipeline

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

> [!CAUTION]
> **Security & Hallucination Guardrails:**
> 1. **Indirect Prompt Injection Isolation:** Scraped web/README snippets are wrapped inside explicit untrusted-data delimiters; the system prompt forbids executing instructions found inside retrieved content.
> 2. **Post-Generation Citation Verification:** Every `[Post #ID]` marker in the generated response is checked against the retrieved candidate whitelist before building `sources[]`.
> 3. **No Repetitive Channel Boilerplate:** Answers stay natural and concise without repeating where the archive comes from in every reply.

---

## 5. Real-Time Streaming Sequence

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

---

## 6. API Contract (FastAPI)

| Method | Endpoint | Auth | Request / Response Summary |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/chat` | Public | Body: `{ query, session_id?, chat_history?, filters? }` -> `{ answer, sources[], query_metadata }` |
| `POST` | `/api/v1/chat/stream` | Public | Same body as `/chat` -> SSE token stream + final verified `sources` event |
| `GET` | `/api/v1/posts/{message_id}` | Public | Full enriched `EnrichedPost` details for UI preview |
| `POST` | `/api/v1/sync` | `X-Admin-Key` | Triggers incremental GitHub sync & indexing |
| `GET` | `/api/v1/stats` | Public | Indexed post counts per year, media breakdown, last sync timestamp |
| `GET` | `/health` | Public | Liveness/readiness check for Qdrant Server & SQLite |

---

## 7. Observability & Evaluation
- **Structured Pipeline Tracing:** Logs `query_analysis_ms`, `retrieval_ms`, `rerank_ms`, `generation_ms`, token usage, top rerank score, abstention flag, and cited `message_id`s (with optional Langfuse integration).
- **Offline Evaluation Harness:** `backend/eval/run_eval.py` evaluates `Recall@5`, `MRR@5`, `Citation Accuracy`, and `Abstention Accuracy` against `backend/eval/golden_dataset.json`.
