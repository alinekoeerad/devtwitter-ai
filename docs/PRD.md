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

Yearly chat exports are published as JSON files in [`DevTwitter/devtwitter-data`](https://github.com/DevTwitter/devtwitter-data), with media assets hosted under `https://media.dvtw.ir/`. The goal is to transform years of unstructured channel posts into a searchable, conversational knowledge base accessible via both a **Modern RTL Web Application** and a **Telegram Bot**, while remaining **zero-cost for embeddings** and **resilient to free-tier API rate limits**.

---

## 2. Channel Branding & Attribution

- **Official Channel Logos:** [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) (mirrored to `frontend/public/images/devtwitter-logo.jpg` for the dark theme and browser favicon), paired with `frontend/public/images/devtwitter-logo-light.jpg` (light theme variant swapped automatically via `DevTwitterLogo.tsx`).

> [!IMPORTANT]
> **Attribution Design Rule:**
>
> - **Dedicated Section:** Active Web UI attribution is rendered in the minimal `@DevTwitter` footer of `FilterSidebar.tsx` (theme-matched DevTwitter logo, live post count from `GET /api/v1/stats`, and a link to `https://t.me/DevTwitter`; `ChannelAttributionCard.tsx` also exists as a standalone/unmounted component with both Telegram and GitHub links). The Telegram Bot credits `@DevTwitter` in `/start` and `/about`.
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

### 4.1 Data Ingestion, Smart Filtering & Offline GPU Backfill

- **Automated GitHub Sync & Layered Backfill:** Dynamically discover and fetch yearly JSON files from `DevTwitter/devtwitter-data` with SHA diffing, incremental message updates, `--dry-run` full media inventory (item counts, total MB per media type, **filtered vs. actionable counts**, and estimated API cost), `--tiers` (`text,web` for zero-cost backfill, then `image`, then `audio,video`), and `--limit`.
- **Zero-Cost Local Embeddings:** Compute Dense vectors locally on CPU via `fastembed` (`intfloat/multilingual-e5-large`, using `passage_embed` at index time and `query_embed` at query time) alongside `Qdrant/bm25` sparse vectors—incurring **zero** embedding API cost or TPM rate limits.
- **Offline GPU Media Backfill (Kaggle/Colab) & Ongoing Sync:**
  - `backend/scripts/media_cache_io.py` supports `--export-pending media_manifest.jsonl` and `--import-cache media_cache.jsonl` (marking affected posts `is_dirty=True` for Qdrant re-indexing).
  - An optional standalone GPU worker (`backend/scripts/offline_media_worker.py`) processes historical media on free Kaggle/Colab GPUs (`faster-whisper` `large-v3-turbo` for audio/video soundtracks + `Qwen2.5-VL-7B-Instruct` 4-bit for images & 2–3 video keyframes).
  - Ongoing incremental updates (daily/weekly new posts) use free-tier cloud APIs (`google-genai` Gemini Flash by default, or Groq Whisper / OpenAI-compatible providers via `.env`).
- **Smart Media Pre-Filtering & Lightweight Video Strategy:**
  - Skip `animation` (GIFs) and `sticker` media from heavy multimodal processing by default (`SKIP_ANIMATIONS=true`), retaining lightweight metadata only.
  - Prioritize Vision/OCR for images with short captions or no external article links (`IMAGE_OCR_MAX_CAPTION_CHARS=300`, `SKIP_BANNER_IMAGES_WITH_LINKS=true`).
  - For videos, default to extracting the audio track (`ffmpeg` -> speech transcription) + 2–3 sampled keyframes (`VIDEO_EXTRACT_MODE=audio_keyframes`) rather than uploading raw 50MB video files unless explicitly enabled.
- **Dirty-Flag & Stale Cleanup:** When a new child reply arrives (or offline `MediaCache` is imported), mark the parent post `is_dirty=True` in SQLite so `correction_notes` / new media trigger re-chunking and re-indexing even when `raw_hash` is unchanged. Delete stale Qdrant points for `message_id` before upserting deterministic `uuid5` points into `devtwitter_multilingual_e5_large`.
- **Universal Attachment & Link Processing:**
  - Rich text & code blocks (`text` / `text_entities`) with canonical Persian normalization (`utils/persian.py` converting ZWNJ to space for BM25 while preserving display `clean_text` and English identifiers).
  - Bidirectional **Reply Threads** (`reply_to_message_id`, `child_reply_ids`, `correction_notes`) and `forwarded_from`.
  - External URLs (articles via `trafilatura`, GitHub READMEs, YouTube transcripts) with manual SSRF redirect-hop validation (`follow_redirects=False`).
  - Documents & Archives (PDF via PyMuPDF + Vision fallback, UTF-8 code/text, safe `.zip`/`.tar.gz` inspection) and interactive `poll` / `reactions` (normalized with `log1p` tie-breaking).

### 4.2 RAG Engine & Retrieval Quality

- **Provider-Agnostic LLM Layer:** Support `google-genai` (`gemini-2.5-flash` primary + `gemini-3.5-flash-lite` fast routing with automatic `404` fallback and `ThinkingConfig(thinking_budget=0)` on Gemini 2.5 JSON calls) alongside OpenAI-compatible free-tier providers (e.g., Groq, OpenRouter `:free` models) via `.env` for query analysis and answer synthesis.
- **Single-Call Intent Routing & Contextualization:** `query_analyzer.py` outputs `intent` (`retrieve` | `history_only` | `chitchat`), standalone rewrite, metadata filters, and FA/EN variants in one structured LLM call (defaulting to `retrieve` when uncertain, e.g., *"give me another example"*).
- **Hybrid Search + Reranking:** Concurrent local `fastembed` Dense (`query_embed` on `intfloat/multilingual-e5-large`) + Sparse (`Qdrant/bm25` excluding the `[Post #ID | Date | Sources...]` contextual header) via RRF, multi-year & content-type metadata filtering (`years: list[int]` via Qdrant `MatchAny`, `year`, and `content_types`; `hashtags` is payload-indexed in Qdrant and searchable via BM25, though not exposed as a query-time filter), pinned multilingual cross-encoder reranking (`jina-reranker-v2-base-multilingual` or `rerank-v3.5`, or binary `can_answer: bool` LLM fallback).
- **Abstention Gate Before Popularity Boost:** Execute the Abstention Gate (`JINA_MIN_SCORE` / `COHERE_MIN_SCORE` / `can_answer`) **before** applying `log1p`-normalized `reaction_score` tie-breaking so popularity never bypasses abstention.
- **Streaming Citation State Machine & Verification:** Never emit unverified `[Post #ID]` tokens to clients. Buffer in SSE **only** when `[` is followed by a prefix of `Post #` (so code like `arr[0]` is never delayed), validate against the whitelist (including prior turns' `cited_post_ids` on all non-`chitchat` follow-up turns), strip/fix invalid IDs before emitting, and persist the **sanitized** assistant text to `ChatMessage`.

### 4.3 Dual-Channel User Interfaces

- **Web Application (Primary UI, Docker port `3010:3000`):** Full Persian RTL layout (`dir="rtl"`), Dark (`Logo Graphite`) & Light (`Warm Soft Paper`) themes with theme-matched logos (`devtwitter-logo.jpg` / `devtwitter-logo-light.jpg`) and browser favicon, per-block `dir="auto"` syntax-highlighted code, SSE streaming using unguessable `UUIDv4` `session_id`s (no `chat_history` in request body), dynamic multi-year + content-type Glass Popover filters (`FilterBar.tsx` + `FilterSidebar.tsx`) populated from `GET /api/v1/stats`, live Top-3 popular questions from `GET /api/v1/popular-questions`, `ApiSettingsModal.tsx` (per-IP daily quota, transient BYOK + Owner `X-Admin-Key` tabs, `localStorage`/`sessionStorage` key persistence options, and live `/api/v1/models`), session management (Pin/Rename/Delete/Search + `DELETE /api/v1/sessions/{session_id}`), Export MD, `PostInspectorDrawer.tsx`, and `react-markdown` remote `<img>` exfiltration guard (allowing only `https://media.dvtw.ir/` and blocking all other remote `<img>` tags).
- **Telegram Bot (`aiogram` v3):** Connected to FastAPI over HTTP (`BACKEND_API_URL`) with internal `X-Bot-Secret` header (`BOT_INTERNAL_SECRET`) for `tg_<chat_id>` sessions; enforces per-chat daily free quota (`DEFAULT_DAILY_FREE_QUOTA`, bypassed by `TELEGRAM_ADMIN_IDS` + `ADMIN_API_KEY` or personal BYOK key); supports live SSE streaming edits, Markdown-to-Telegram-HTML formatting (`formatting.py`, converting Markdown tables into mobile `<blockquote>` cards and `[Post #ID]` into clickable links), auto-registered menu commands (`set_my_commands`), `/start` with live Top-3 popular questions, `/new` session reset, dynamic multi-year `/year` inline keyboard, `/api` (transient in-memory BYOK Gemini API key with immediate chat message deletion & live validation, plus quota dashboard), `/model` (paginated live Gemini model selector via `GET /api/v1/models`), visual `/stats` card, `/about`, `/help`, `/sync` (guarded by `TELEGRAM_ADMIN_IDS` + `ADMIN_API_KEY`), and 2-column compact source buttons.

---

## 5. Evaluation & Quality Bar

> [!TIP]
> Maintain a split evaluation suite in `backend/eval/`:
>
> - **`golden_dev.json`** (currently 5 starter questions; target `~25`) for tuning retrieval thresholds, RRF weights, and prompts.
> - **`golden_test.json`** (currently 6 starter held-out questions; target `~25–35`, explicitly including ZWNJ variants like `می‌خواهم/میخواهم` and bilingual pairs like `داکر/Docker`) for unbiased verification, reporting **95% confidence intervals** on the evaluation gate.
> - **Automated `pytest` Unit Tests** enforce `Citation ID Validity == 1.00`, Persian normalization, SSRF hop checks, dirty-flag chunking, and `media_cache_io.py` import/export idempotency.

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
>
> - **TTFT Targets:** `p50 <= 1.5s`, `p95 <= 3.0s` for `retrieve` turns; `p50 <= 0.8s` for `history_only` / `chitchat` turns.
> - **Session & API Security:** Server-side history only (`MAX_HISTORY_TURNS=8`); public clients blocked from `tg_*` sessions; per-IP rate limiting (`slowapi`, `CHAT_RATE_LIMIT=20/minute`); split daily cost caps (`MAX_DAILY_CHAT_COST_USD`, `MAX_DAILY_INGESTION_COST_USD`).
> - **SQLite WAL Discipline:** Requires local disk storage (never NFS/network filesystems) with short, batched ingestion write transactions.
> - **Fault Tolerance & Security:** Exponential backoff + jitter on `429`/`5xx`; `follow_redirects=False` SSRF redirect-hop validation (`http`/`https` only); Zip Bomb/Path Traversal limits; Indirect Prompt Injection delimiters; frontend Markdown remote `<img>` guard.
