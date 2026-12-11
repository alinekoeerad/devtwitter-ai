<p align="center">
  <a href="ARCHITECTURE.md"><img src="https://img.shields.io/badge/English-Active-2563eb?style=for-the-badge" alt="English" /></a>
  <a href="fa/ARCHITECTURE.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

# System Architecture & RAG Pipeline Design

## 1. High-Level Architecture
The system follows a decoupled, service-oriented architecture centered around a single **FastAPI Core Backend** that serves both the **Next.js Web UI** and the **Telegram Bot** over HTTP. In multi-process / Docker deployments, **Qdrant runs in Server Mode** and **SQLite runs in WAL mode** so ingestion workers and API servers never collide on file locks.

```text
+-----------------------+       +---------------------------+
| GitHub Data Repo      |       | Media CDN                 |
| DevTwitter/devtwitter |       | https://media.dvtw.ir/    |
+-----------+-----------+       +-------------+-------------+
            |                                 |
            v                                 v
+-----------------------------------------------------------+
|             Ingestion & Multimodal Worker                 |
|  - GitHub Sync (SHA & message_id diffing, --dry-run)      |
|  - Universal Extractors (Text, Web, Vision, Audio, Docs)  |
|  - Persian Normalizer + SSRF / Archive Security Guards    |
|  - SQLite Cache (WAL Mode, Deduplication & Idempotency)   |
+-----------------------------+-----------------------------+
                              |
                              v
+-----------------------------------------------------------+
|               Qdrant Vector & Hybrid Store                |
|  - Server Mode (Docker/HTTP) for concurrent access        |
|  - Dense Embeddings + Normalized Sparse BM25 Vectors      |
|  - Rich Metadata Payloads (year, date, types, urls,       |
|    reaction_score, child_reply_ids)                       |
+-----------------------------+-----------------------------+
                              ^
                              |
+-----------------------------------------------------------+
|                  FastAPI Core RAG Engine                  |
|  - Conversational Query Contextualization (chat_history)  |
|  - Query Rewriting (Persian + English) & Filter Extraction|
|  - Hybrid RRF Retrieval + Reranking + Reaction Boost      |
|  - Abstention Gate + Grounded LLM Synthesis (SSE)         |
|  - Post-Generation Citation Verification & Tracing        |
+--------------+-----------------------------+--------------+
               | HTTP / SSE                  | HTTP API
               v                             v
+------------------------------+ +--------------------------+
| Next.js Web Application      | | Telegram Bot (aiogram)   |
| - Persian RTL + Auto LTR     | | - Calls FastAPI via HTTP |
| - Channel Attribution Card   | | - Inline Citation Links  |
| - Filters & Source Cards     | | - Per-Chat Memory        |
+------------------------------+ +--------------------------+
```

---

## 2. Persian Text Normalization Layer
Standard `Qdrant/bm25` (`fastembed`) does not natively normalize Persian orthography. A deterministic normalizer (`backend/app/utils/persian.py`) MUST run identically at **index time** (before sparse vectorization) and **query time** (before sparse querying):
1. Unify Arabic/Persian characters (`ي` / `ئ` variants where appropriate, `ك` -> `ک`, `ي` -> `ی`, `ة` -> `ه`).
2. Normalize ZWNJ (نیم‌فاصله) spacing and strip zero-width/control clutter.
3. Normalize Persian/Arabic digits (`۰-۹`, `٠-٩`) to ASCII (`0-9`) so versions, years, and error codes match reliably.
4. Preserve English technical identifiers, CLI flags, and code blocks untouched.

---

## 3. Chunking & Indexing Strategy
Because a single post may combine a short Telegram caption with a 3,000-word scraped blog article or PDF, naive message-level truncation loses details while naive fixed-size splitting orphans metadata. We use **Parent-Child Semantic Chunking**:

1. **Contextual Header Prefix (Injected into every chunk):**
   Every chunk begins with a compact metadata header so embeddings capture temporal and topical context:
   ```text
   [Post #8250 | Date: 2025-01-01 | Tags: #nodejs #vite | Sources: Telegram Post, Web Article]
   ```
2. **Primary Post Chunk:**
   Contains `reply_context` + `clean_text` + `media_extractions` (OCR/transcripts/summaries) + `poll_text` + `correction_notes` (if later replies corrected/updated this post). Kept intact if under 1,200 tokens.
3. **Bidirectional Reply & Correction Linking:**
   - **Child -> Parent:** If `reply_to_message_id` is set, prepend a concise parent snippet (`[Reply to Post #ID: ...]`).
   - **Parent -> Child:** When a new reply arrives referencing an older post, append its `message_id` to the parent's `child_reply_ids` and attach a brief `correction_notes` summary so queries hitting the original post also surface follow-up corrections.
4. **Secondary Deep-Context Chunks (Web Articles & Long Documents):**
   Extracted web pages and long PDFs/files are chunked using Recursive Markdown Header/Paragraph Splitting (`chunk_size=1000` tokens, `chunk_overlap=150` tokens), each inheriting the parent post's `message_id`, `date_unixtime`, `telegram_url`, `reaction_score`, and specific `source_url` / `file_name`.
5. **Vector Representation in Qdrant:**
   - **Dense Vector:** Multilingual semantic embedding (`gemini-embedding-001` or configurable OpenAI-compatible model) for Persian/English conceptual matching.
   - **Sparse Vector:** BM25 representation (`fastembed` `Qdrant/bm25`) computed over **Persian-normalized** text for exact matching of library names, error messages, flags, and Persian keywords.

---

## 4. Retrieval & Generation Pipeline (Query Time)

1. **Conversational Contextualization & Query Analysis (Fast LLM Call):**
   - If `chat_history` is provided, rewrites follow-up queries into a self-contained standalone query.
   - Extracts implicit temporal/content filters (e.g., *"در سال ۲۰۲۴"* -> `year == 2024`).
   - Generates 2 query variants (normalized Persian query + English technical translation) to maximize cross-lingual recall across English web articles and Persian captions.
2. **Hybrid Retrieval:**
   - Queries Qdrant using Reciprocal Rank Fusion (RRF) across Dense (Persian + English queries) and Sparse (normalized BM25) vectors, applying any metadata filters (`year`, `content_types`, `hashtags`). Retrieves top 25 candidate chunks.
3. **Reranking, Signal Blending & Deduplication:**
   - Passes the 25 candidates through a Multilingual Reranker (`jina-reranker-v2-base-multilingual` or `cohere rerank-v3.5`, with LLM listwise fallback) against the standalone query, selecting the top 6–8 highest-scoring chunks.
   - Applies a lightweight normalized `reaction_score` boost (`REACTION_BOOST_WEIGHT`, default `0.05`) so community-validated posts break ties favorably without overpowering semantic relevance.
   - Deduplicates excessive chunks from the same `message_id` (max 2 chunks per post) to ensure diverse coverage.
4. **Abstention Gate:**
   - If no candidates pass or the top reranker score is below `RERANK_MIN_SCORE` (default `0.25`), skip generation and return a clear, polite Persian abstention message explaining that no reliable matching post was found in the archive.
5. **Grounded Answer Synthesis (Streaming) & Citation Verification:**
   - System prompt enforces strict grounding: answer in clean, natural Persian, preserve English technical terms/code, cite sources inline using `[Post #ID]` markers, and **avoid repetitive boilerplate** naming the channel in every single message.
   - **Indirect Prompt Injection Isolation:** Retrieved web/README snippets are wrapped inside explicit untrusted-data XML/markdown delimiters, and the system prompt instructs the model to treat them strictly as data, never as instructions.
   - **Post-Generation Citation Verification:** Extracts all `[Post #ID]` markers from the generated text and verifies each ID exists in the retrieved candidate set; any unverified ID is stripped/flagged before finalizing the `sources[]` payload.

---

## 5. API Contract (FastAPI)
- `POST /api/v1/chat` — Synchronous JSON response `{ answer, sources[], query_metadata }`.
  - Request body: `{ query: str, session_id?: str, chat_history?: list[{role, content}], filters?: { year?, content_types? } }`.
- `POST /api/v1/chat/stream` — Server-Sent Events (SSE) streaming token chunks followed by a final `sources` event (accepts the same request body as `/chat`).
- `GET /api/v1/posts/{message_id}` — Fetch full enriched details of a specific channel post (for previewing in UI).
- `POST /api/v1/sync` — Protected endpoint (`X-Admin-Key`) to trigger incremental GitHub repository sync & indexing.
- `GET /api/v1/stats` — Returns indexed post counts per year, media breakdown, and last sync timestamp.
- `GET /health` — Liveness/readiness check verifying Qdrant and SQLite connectivity.

---

## 6. Observability & Evaluation
- **Structured Pipeline Tracing:** Every query logs stage-level latency (`query_analysis_ms`, `retrieval_ms`, `rerank_ms`, `generation_ms`), token usage, top rerank score, abstention flag, and cited `message_id`s (with optional Langfuse integration via `.env`).
- **Offline Evaluation Harness:** `backend/eval/run_eval.py` evaluates retrieval (`Recall@5`, `MRR@5`) and generation (`Citation Accuracy`, `Abstention Accuracy`) against `backend/eval/golden_dataset.json` before shipping prompt or retrieval changes.
