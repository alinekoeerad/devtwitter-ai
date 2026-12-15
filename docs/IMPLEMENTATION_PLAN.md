<p align="center">
  <a href="IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/English-Active-0284c7?style=for-the-badge" alt="English" /></a>
  <a href="fa/IMPLEMENTATION_PLAN.md"><img src="https://img.shields.io/badge/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-Switch-1e293b?style=for-the-badge" alt="نسخه فارسی" /></a>
</p>

<p align="center">
  <a href="../README.md">🏠 README</a> ·
  <a href="PRD.md">📋 PRD</a> ·
  <a href="ARCHITECTURE.md">🏗️ Architecture</a> ·
  <a href="TECH_STACK.md">⚙️ Tech Stack</a> ·
  <a href="DATA_SCHEMA.md">🗄️ Data Schema</a> ·
  <strong>🗺️ Implementation Plan</strong>
</p>

# Phased Implementation Plan

Execute this project phase by phase. Complete and verify each checkpoint before moving to the next. **Phases 4 and 5 can run in parallel after Phase 3** (or sequentially if executed by a single agent).

## Roadmap Pipeline

```mermaid
flowchart LR
    classDef p fill:#0c4a6e,stroke:#0284c7,color:#f0f9ff
    classDef bf fill:#1e293b,stroke:#f59e0b,color:#fef3c7
    classDef gate fill:#1e293b,stroke:#38bdf8,color:#f8fafc

    P1["Phase 1: Core, Qdrant Compose, Local E5 & Text Sync"]:::p --> P2["Phase 2: Web/Media Extractors & Offline GPU Bridge"]:::p
    P2 --> BF["Corpus Backfill (1+ Yr text,web + Sampled/GPU image)"]:::bf
    BF --> P3["Phase 3: RAG Engine, Streaming Guard & Eval Gate"]:::p
    P3 --> P4["Phase 4: Next.js 15 RTL Web UI"]:::gate
    P3 --> P5["Phase 5: Telegram Bot & Full Docker"]:::gate
```

## Phase Summary

| Phase | Goal | Key Verification Gate | Status |
| :--- | :--- | :--- | :--- |
| **Phase 1** | Scaffolding, Qdrant Compose, SQLite (WAL), Local E5 + BM25, Text Sync & Unit Tests | 50 msgs in SQLite + Qdrant (`devtwitter_multilingual_e5_large`) at $0 embedding cost; `test_persian` & `test_chunking` pass | `Pending` |
| **Phase 2** | Web/Doc Extractors, Smart Media Filter, Offline GPU `media_cache_io.py` & Corpus Backfill | 20 diverse posts cached; `test_security` & `test_media_cache_io` pass; 1+ yr `text,web` + sampled/imported `image` backfilled | `Pending` |
| **Phase 3** | Server Sessions, Provider-Agnostic LLM, Intent Routing, Citation Guard, Eval & Unit Tests | `test_citation_stream` (`1.00`), `Recall@5 >= 0.85`, `MRR@5 >= 0.70`, `Faithfulness >= 0.90`, `Abstention >= 0.90` + 95% CIs + TTFT | `Pending` |
| **Phase 4** | Next.js 15 RTL UI (`UUIDv4` session, dynamic years, `<img>` guard, Attribution Card) | End-to-end streaming, follow-ups, dynamic filters, source links & attribution card | `Pending` |
| **Phase 5** | `aiogram` v3 Bot (`X-Bot-Secret`) + Full Docker Compose | Web UI & Bot run concurrently against Qdrant Server & SQLite WAL with zero locks | `Pending` |

---

## Phase 1: Project Scaffolding, Databases & Zero-Cost Text Ingestion
**Goal:** Set up repository structure, minimal Qdrant `docker-compose.yml`, SQLite persistence (local-disk WAL mode), Qdrant hybrid collection with local CPU `fastembed` (`intfloat/multilingual-e5-large`), Persian normalization, text-only GitHub ingestion, and unit tests.

- [ ] Create the directory structure defined in [`docs/TECH_STACK.md`](TECH_STACK.md) along with `requirements.txt`, `.env.example`, and a minimal `docker-compose.yml` running the `qdrant` server (`QDRANT_MODE=server` is required from Phase 1).
- [ ] Implement `backend/app/config.py` using `pydantic-settings` (including `EMBEDDING_MODEL=intfloat/multilingual-e5-large`, `EMBEDDING_DIM=1024`, `QDRANT_COLLECTION_NAME=devtwitter_multilingual_e5_large`, multi-provider LLM/Groq Whisper settings, and smart media filter flags).
- [ ] Implement `backend/app/utils/persian.py` for canonical Persian normalization (`ي/ك` -> `ی/ک`, Persian/Arabic numerals -> ASCII, ZWNJ -> regular space for BM25 while preserving display `clean_text` and English identifiers like `useEffect` and `--max-old-space-size`).
- [ ] Implement SQLite models in `backend/app/db/sqlite.py` with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` (local disk only, short batched write transactions):
  - `Posts` (`raw_hash`, `is_dirty`, `normalized_text`, metadata, `child_reply_ids`, `correction_notes`, extraction status).
  - `UrlCache`, `MediaCache`, `SyncState`, `ChatSession`, and `ChatMessage`.
- [ ] Implement `backend/app/db/qdrant.py` initializing collection `devtwitter_multilingual_e5_large` with local CPU `fastembed` Dense (`intfloat/multilingual-e5-large`, `passage_embed` at index time / `query_embed` at query time, with contextual header) + Sparse (`Qdrant/bm25` **excluding** contextual header) vectors, payload indexes (`year`, `date_unixtime`, `content_types`, `hashtags`), stale-point deletion by `message_id`, and deterministic `uuid5(NAMESPACE, f"{message_id}:{chunk_idx}")` point IDs.
- [ ] Implement `backend/app/ingestion/github_sync.py` and `text_parser.py` to fetch `{YEAR}.json` files dynamically from `DevTwitter/devtwitter-data`, reconstruct rich text/code blocks, resolve bidirectional **Reply Threads** (marking parent `is_dirty=True` when a child reply arrives), extract links/hashtags, and support `--dry-run` (full media inventory: counts, MB per type, **filtered vs. actionable counts**, estimated API cost), `--tiers`, and `--limit` in `scripts/run_sync.py`.
- [ ] Add `pytest` unit tests in `backend/tests/test_persian.py` and `backend/tests/test_chunking.py` (covering ZWNJ normalization, English identifier preservation, `is_dirty`, `uuid5` determinism, and stale-chunk deletion).

> [!TIP]
> **Phase 1 Verification Checkpoint:** Start `qdrant` via `docker-compose up -d qdrant`, run `pytest backend/tests/test_persian.py backend/tests/test_chunking.py`, then run `python -m scripts.run_sync --years 2025 --tiers text --limit 50` and verify 50 messages are stored in SQLite and searchable in Qdrant (`devtwitter_multilingual_e5_large`) with zero embedding API calls.

---

## Phase 2: Universal Extractors, Smart Filtering, Offline GPU Backfill & Corpus Backfill
**Goal:** Enrich messages with web/document/media extractors, implement smart media pre-filtering and offline Kaggle/Colab GPU `MediaCache` import/export, then backfill a substantial evaluation corpus.

- [ ] Implement `backend/app/utils/security.py` (`follow_redirects=False` SSRF redirect-hop validation, `http`/`https`-only schemes, Zip Bomb & Path Traversal guards) and `backend/app/utils/retry.py` (exponential backoff + jitter for `429`/`5xx`).
- [ ] Implement `backend/app/ingestion/web_extractor.py` for GitHub repos (`README.md` + metadata), YouTube transcripts (graceful skip on IP block), and general web articles via `httpx` (`follow_redirects=False` + hop check) + `trafilatura` with semaphore concurrency (`MAX_CONCURRENT_EXTRACTIONS`) and SQLite caching.
- [ ] Implement `backend/app/ingestion/media_extractor.py` resolving `media_domain` (`https://media.dvtw.ir/`) with smart pre-filtering & multi-provider ongoing APIs:
  - Skip `animation` (GIFs) and `sticker` from heavy processing (`SKIP_ANIMATIONS=true`).
  - Images (`photo`, `image/*`): prioritize short-caption / no-link images (`IMAGE_OCR_MAX_CAPTION_CHARS=300`, `SKIP_BANNER_IMAGES_WITH_LINKS=true`) -> Gemini Flash Vision OCR + technical summary.
  - Audio/Voice (`voice_message`, `audio/*`) -> Groq Whisper (`whisper-large-v3-turbo`) or Gemini Flash fallback.
  - Video (`video_file`, `video/*`) -> default `VIDEO_EXTRACT_MODE=audio_keyframes` (`ffmpeg` audio track transcription + 2–3 sampled keyframes); raw 50MB upload via Gemini Files API (delete after processing) opt-in only.
  - Documents (`application/pdf` via PyMuPDF + Vision fallback; UTF-8 code/text; `.zip`/`.tar.gz` safe inspection) and `poll` formatting.
- [ ] Implement `backend/scripts/media_cache_io.py` (`--export-pending media_manifest.jsonl`, `--import-cache media_cache.jsonl` marking affected posts `is_dirty=True`) and `backend/scripts/offline_media_worker.py` (standalone Kaggle/Colab GPU script using `faster-whisper` `large-v3-turbo` + `Qwen2.5-VL-7B-Instruct` 4-bit).
- [ ] Integrate extractors into `backend/app/ingestion/pipeline.py` using **Post-to-Chunk Hierarchy** and enforcing `MAX_DAILY_INGESTION_COST_USD`.
- [ ] Add `pytest` unit tests in `backend/tests/test_security.py` (SSRF redirect-hop blocking, non-http scheme rejection, Zip Bomb / Path Traversal rejection) and `backend/tests/test_media_cache_io.py` (manifest export, idempotent cache import, and `is_dirty=True` propagation).
- [ ] **Corpus Backfill:** Run `python -m scripts.run_sync --years 2025 --tiers text,web` (full year at zero embedding API cost) plus sampled or offline GPU-imported `image` data (`--tiers text,web,image` or `media_cache_io.py --import-cache` + `run_sync.py`) before Phase 3 evaluation.

> [!TIP]
> **Phase 2 Verification Checkpoint:** Run `pytest backend/tests/test_security.py backend/tests/test_media_cache_io.py`; test ingestion on 20 diverse messages; confirm smart filtering skips GIFs/stickers, `MediaCache`/`UrlCache` populate cleanly, zero crashes on dead/403 links, and complete the 1-year `text,web` + sampled/imported `image` Corpus Backfill.

---

## Phase 3: Core RAG Engine, FastAPI Endpoints & Evaluation Harness
**Goal:** Build server-side session management, provider-agnostic LLM calls, intent routing, local `query_embed` hybrid retrieval, calibrated reranking, streaming citation guard, and automated evaluation.

- [ ] Implement server-side `ChatSession` / `ChatMessage` history (`MAX_HISTORY_TURNS=8`) in `routes_chat.py` (remove `chat_history` from request body; enforce `UUIDv4` Web sessions and `X-Bot-Secret` header for `tg_<chat_id>` sessions; add `slowapi` `CHAT_RATE_LIMIT` and `MAX_DAILY_CHAT_COST_USD`).
- [ ] Implement a provider-agnostic LLM client wrapper supporting `google-genai` (Gemini Flash) and OpenAI-compatible free-tier APIs (Groq, OpenRouter `:free`) via `.env`.
- [ ] Implement `backend/app/rag/query_analyzer.py` (single structured LLM call outputting `intent` (`retrieve` | `history_only` | `chitchat`, defaulting to `retrieve` when uncertain), standalone rewrite, year/content filters, and normalized FA/EN variants).
- [ ] Implement `backend/app/rag/retriever.py` (local `fastembed` `query_embed` + Qdrant Hybrid RRF search -> pinned `jina-reranker-v2-base-multilingual` / `rerank-v3.5` / LLM `can_answer: bool` fallback -> **Abstention Gate before** `log1p`/percentile `reaction_score` boost -> per-post deduplication).
- [ ] Implement `backend/app/rag/generator.py` (grounded Persian prompt passing post dates for temporal awareness, Indirect Prompt Injection delimiters, no repetitive channel boilerplate per message, and **Streaming Citation State Machine** buffering only on `[` + prefix of `Post #` so `arr[0]` is never delayed, validating against whitelist including prior turns' `cited_post_ids` on `history_only`, and persisting sanitized assistant text to `ChatMessage`).
- [ ] Implement FastAPI routes (`routes_chat.py`, `routes_posts.py`, `routes_admin.py`, `/health`) with SSE streaming (`/api/v1/chat/stream`) and TTFT/stage latency logging.
- [ ] Add `pytest` unit tests in `backend/tests/test_citation_stream.py` proving `Citation ID Validity == 1.00`, zero delay on `arr[0]`, `history_only` prior-turn whitelisting, and sanitized DB persistence.
- [ ] Create `backend/eval/golden_dev.json` (~25 tuning questions), `backend/eval/golden_test.json` (~25–35 held-out questions including ZWNJ variants `می‌خواهم/میخواهم` and bilingual pairs `داکر/Docker`), and `backend/eval/run_eval.py` (reporting `Recall@5`, `MRR@5`, `Faithfulness` via LLM-as-a-Judge, `Abstention Accuracy`, and **95% confidence intervals**).

> [!TIP]
> **Phase 3 Verification Checkpoint:** Run `pytest backend/tests/test_citation_stream.py`; query `/api/v1/chat` with image-only/web-only questions, a follow-up question, and an out-of-domain question; run `python -m eval.run_eval` against `golden_test.json` and verify `Recall@5 >= 0.85`, `MRR@5 >= 0.70`, `Faithfulness >= 0.90`, `Abstention Accuracy >= 0.90`, and TTFT targets (`p50 <= 1.5s`, `p95 <= 3.0s`).

---

## Phase 4: Next.js Web Application (RTL UI) — *Parallelizable with Phase 5*
**Goal:** Build a polished, responsive Persian web interface with dedicated DevTwitter channel attribution and Markdown security guards.

- [ ] Initialize Next.js 15 + TypeScript + Tailwind CSS in `frontend/` with `Vazirmatn` font and RTL layout (`<html lang="fa" dir="rtl">`).
- [ ] Copy [`docs/assets/devtwitter-logo.jpg`](assets/devtwitter-logo.jpg) to `frontend/public/images/devtwitter-logo.jpg` and build `ChannelAttributionCard.tsx` (in sidebar/footer) crediting `@DevTwitter` and `DevTwitter/devtwitter-data`.
- [ ] Build `ChatWindow.tsx` and `MessageBubble.tsx` generating/persisting a `UUIDv4` `session_id` (without sending `chat_history` in request bodies), consuming SSE streams, rendering `dir="auto"` syntax-highlighted code blocks, and **blocking arbitrary remote `<img>` tags** in `react-markdown` (allowing only `https://media.dvtw.ir/` or disabling remote images).
- [ ] Build `SourceCard.tsx` displaying cited Telegram post metadata, badges (`متن`, `تصویر`, `لینک وب`, `فایل`, `صوت/ویدیو`), extracted context preview, and external links.
- [ ] Build `FilterSidebar.tsx` dynamically populating Year filters from `GET /api/v1/stats` (no hardcoded year list) alongside Content-Type filters and archive stats.

> [!TIP]
> **Phase 4 Verification Checkpoint:** Run backend + frontend locally and verify end-to-end streaming chat, server-managed multi-turn follow-ups, dynamic year filters, `<img>` exfiltration blocking, source links, and the DevTwitter attribution card.

---

## Phase 5: Telegram Bot Integration & Full Docker Deployment — *Parallelizable with Phase 4*
**Goal:** Connect the Telegram bot interface via authenticated HTTP API and extend `docker-compose.yml` with all services.

- [ ] Implement `backend/app/bot/bot.py` and `handlers.py` using `aiogram` v3:
  - Commands: `/start`, `/about` (both crediting `@DevTwitter` and `DevTwitter/devtwitter-data`), `/help`, `/year <YYYY>`, `/stats`, and admin `/sync`.
  - Direct Q&A calling FastAPI over HTTP (`BACKEND_API_URL`) with `X-Bot-Secret` (`BOT_INTERNAL_SECRET`) and `session_id="tg_<chat_id>"`, clean formatting (without repetitive source boilerplate in every reply), and Inline Keyboard URL buttons (`پست #8250 در کانال`).
- [ ] Extend `docker-compose.yml` (created in Phase 1) with `backend`, `bot`, and `frontend` services alongside `qdrant`, create `backend/Dockerfile` and `frontend/Dockerfile`, and update `README.md`.

> [!TIP]
> **Phase 5 Verification Checkpoint:** Run `docker-compose up --build` and verify both the Web UI and Telegram Bot work simultaneously against Qdrant Server & SQLite (WAL) with zero lock errors and `tg_*` session isolation verified.
