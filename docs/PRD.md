<p align="center">
  <a href="PRD.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/PRD.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <strong>📋 PRD</strong> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <a href="IMPLEMENTATION_PLAN.md">🗺️ Implementation Plan</a>
</p>

# Product Requirements Document (PRD): DevTwitter RAG Knowledge Assistant

## 1. Project Overview
DevTwitter RAG is an intelligent, multimodal Retrieval-Augmented Generation (RAG) system built on top of the public archive of the Persian software engineering Telegram channel **"DevTwitter | توییت برنامه نویسی"** (`@DevTwitter`).

Yearly chat exports are published as JSON files in [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data), with media assets hosted under `https://media.dvtw.ir/`. The goal is to transform years of unstructured channel posts into a searchable, conversational knowledge base accessible via both a **Modern RTL Web Application** and a **Telegram Bot**.

---

## 2. Channel Branding & Attribution
- **Official Channel Logo:** [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) (mirrored to `frontend/public/images/devtwitter-logo.jpg`).

> [!IMPORTANT]
> **Attribution Design Rule:**
> - **Dedicated Section:** The Web UI features a dedicated **Channel Attribution Card** (sidebar/footer) with the official DevTwitter logo and links to `https://t.me/DevTwitter` and `https://github.com/DevTwitter/devtwitter-data`. The Telegram Bot credits `@DevTwitter` in `/start` and `/about`.
> - **No Repetitive Per-Message Boilerplate:** Chat replies MUST NOT repeat generic boilerplate explaining where the archive comes from in every single message. Replies stay natural and concise, showing Source Cards / `[Post #ID]` citations only when referencing specific posts.

---

## 3. Target Audience & Core Use Cases

| Use Case | User Need & Expected Behavior |
| :--- | :--- |
| **Tool & Resource Discovery** | Ask *"What tools were introduced for Postgres monitoring or Docker?"* -> Curated Persian answer + direct links to `t.me/DevTwitter/<id>` and external repos. |
| **Deep Context Synthesis** | Answer questions whose details live inside attached screenshots (OCR), PDFs, voice notes, videos, or linked blog posts / GitHub READMEs. |
| **Temporal & Yearly Filtering** | Query trends within a specific timeframe (e.g., *"Summarize major JS/Node.js updates shared in 2025"*), and note temporal context when citing older advice (e.g., *"این توصیه مربوط به سال ۲۰۲۱ است"*). |
| **Reply Thread Tracking** | Surface both parent context and follow-up correction replies (`reply_to_message_id` & `child_reply_ids`) via `is_dirty` re-indexing. |
| **Bilingual Technical Precision** | Seamless handling of Persian queries (including ZWNJ variants like `می‌خواهم/میخواهم`), Finglish transliterations, and exact English identifiers (`useEffect`, `--max-old-space-size`). |
| **Multi-Turn Conversations** | Support natural follow-up questions (*"کدش رو به TypeScript بنویس"*) using server-side `ChatSession` / `ChatMessage` history (`MAX_HISTORY_TURNS=8`). |

---

## 4. Functional Requirements

### 4.1 Data Ingestion & Universal Context Extraction
- **Automated GitHub Sync & Layered Backfill:** Dynamically discover and fetch yearly JSON files from `DevTwitter/devtwitter-data` with SHA diffing, incremental message updates, `--dry-run` full media inventory (item counts, total MB per media type, estimated API cost), and `--tiers` (`text,web,image` vs. `audio,video`) so heavy audio/video extraction runs intentionally.
- **Dirty-Flag & Stale Cleanup:** When a new child reply arrives, mark the parent post `is_dirty=True` in SQLite so `correction_notes` trigger re-chunking and re-indexing even when `raw_hash` is unchanged. Delete stale Qdrant points for `message_id` before upserting deterministic `uuid5` points.
- **Universal Attachment & Link Processing:** Extract and normalize:
  - Rich text & code blocks (`text` / `text_entities`) with canonical Persian normalization (`utils/persian.py` converting ZWNJ to space for BM25 while preserving display `clean_text` and English identifiers).
  - Bidirectional **Reply Threads** (`reply_to_message_id`, `child_reply_ids`, `correction_notes`) and `forwarded_from`.
  - External URLs (articles via `trafilatura`, GitHub READMEs, YouTube transcripts) with manual SSRF redirect-hop validation (`follow_redirects=False`).
  - Images (`photo`, `image/*`) via Multimodal Vision/OCR.
  - Audio & Voice (`voice_message`, `audio_file`) and Video/Animations (`video_file`, `animation`) via Gemini Files API (with immediate post-extraction deletion).
  - Documents & Archives (PDF via PyMuPDF + Vision fallback, UTF-8 code/text, safe `.zip`/`.tar.gz` inspection).
  - Interactive elements (`poll` results and `reactions` normalized with `log1p` / within-year percentile).

### 4.2 RAG Engine & Retrieval Quality
- **Single-Call Intent Routing & Contextualization:** `query_analyzer.py` outputs `intent` (`retrieve` | `history_only` | `chitchat`), standalone rewrite, metadata filters, and FA/EN variants in one structured LLM call (defaulting to `retrieve` when uncertain, e.g., *"give me another example"*).
- **Hybrid Search + Reranking:** Dense (`gemini-embedding-001`) + Sparse (`Qdrant/bm25` excluding the `[Post #ID | Date | Sources...]` contextual header) via RRF, metadata filtering (`year`, `content_types`, `hashtags`), pinned multilingual cross-encoder reranking (`jina-reranker-v2-base-multilingual` or `rerank-v3.5`, or binary `can_answer: bool` LLM fallback).
- **Abstention Gate Before Popularity Boost:** Execute the Abstention Gate (`JINA_MIN_SCORE` / `COHERE_MIN_SCORE` / `can_answer`) **before** applying `log1p`-normalized `reaction_score` tie-breaking so popularity never bypasses abstention.
- **Streaming Citation State Machine & Verification:** Never emit unverified `[Post #ID]` tokens to clients. Buffer in SSE **only** when `[` is followed by a prefix of `Post #` (so code like `arr[0]` is never delayed), validate against the whitelist (including prior turns' `cited_post_ids` on `history_only` turns), strip/fix invalid IDs before emitting, and persist the **sanitized** assistant text to `ChatMessage`.

### 4.3 Dual-Channel User Interfaces
- **Web Application (Primary UI):** Full Persian RTL layout (`dir="rtl"`), per-block `dir="auto"` syntax-highlighted code, SSE streaming using unguessable `UUIDv4` `session_id`s (no `chat_history` in request body), dynamic Year filters populated from `GET /api/v1/stats`, Content-Type filters, interactive Source Cards, `ChannelAttributionCard.tsx`, and `react-markdown` remote `<img>` exfiltration guard (allowing only `https://media.dvtw.ir/` or disabling remote images).
- **Telegram Bot:** `aiogram` v3 connected to FastAPI over HTTP (`BACKEND_API_URL`) with internal `X-Bot-Secret` header (`BOT_INTERNAL_SECRET`) for `tg_<chat_id>` sessions, `/start`, `/about`, `/year <YYYY>`, `/stats`, `/sync` (admin), and inline citation URL buttons.

---

## 5. Evaluation & Quality Bar

> [!TIP]
> Maintain a split evaluation suite in `backend/eval/`:
> - **`golden_dev.json`** (~25 questions) for tuning retrieval thresholds, RRF weights, and prompts.
> - **`golden_test.json`** (~25–35 held-out questions, explicitly including ZWNJ variants like `می‌خواهم/میخواهم` and bilingual pairs like `داکر/Docker`) for unbiased verification, reporting **95% confidence intervals** on the ~30-question smoke-test gate.
> - **Automated `pytest` Unit Tests** enforce `Citation ID Validity == 1.00`, Persian normalization, SSRF hop checks, and dirty-flag chunking.

| Metric | Target | Scope |
| :--- | :--- | :--- |
| `Recall@5` | `>= 0.85` | Hybrid RRF + Reranker retrieval across `golden_test.json` |
| `MRR@5` | `>= 0.70` | Ranking precision of the primary relevant post |
| `Faithfulness` | `>= 0.90` | LLM-as-a-Judge grounding score against retrieved context |
| `Abstention Accuracy` | `>= 0.90` | Correct refusal on out-of-archive questions |
| `Citation ID Validity` | `1.00` | Enforced by automated `pytest` unit tests on the streaming state machine |

---

## 6. Non-Functional Requirements

> [!CAUTION]
> **Latency, Security, Cost & Concurrency Guardrails:**
> - **TTFT Targets:** `p50 <= 1.5s`, `p95 <= 3.0s` for `retrieve` turns; `p50 <= 0.8s` for `history_only` / `chitchat` turns.
> - **Session & API Security:** Server-side history only (`MAX_HISTORY_TURNS=8`); public clients blocked from `tg_*` sessions; per-IP/session rate limiting (`slowapi`, `CHAT_RATE_LIMIT=20/minute`); split daily cost caps (`MAX_DAILY_CHAT_COST_USD`, `MAX_DAILY_INGESTION_COST_USD`).
> - **SQLite WAL Discipline:** Requires local disk storage (never NFS/network filesystems) with short, batched ingestion write transactions.
> - **Fault Tolerance & Security:** Exponential backoff + jitter on `429`/`5xx`; `follow_redirects=False` SSRF redirect-hop validation (`http`/`https` only); Zip Bomb/Path Traversal limits; Indirect Prompt Injection delimiters; frontend Markdown remote `<img>` guard.
